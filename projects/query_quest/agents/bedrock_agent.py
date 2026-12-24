"""One Bedrock call that must return data matching a Pydantic model.

There is no agent framework here. The model is forced to "call" one tool,
``submit_result``, whose input is our schema. The tool does nothing; it is only
a reliable way to get structured data instead of free text.
"""

import json
import os
from dataclasses import dataclass

import boto3
from botocore.config import Config
from pydantic import BaseModel, ValidationError

from projects.query_quest.config import model_id, positive_int

FORMAT_RULES = (
    "\nReturn your result using submit_result. Use actual JSON arrays and objects "
    "for nested fields, never JSON encoded inside strings."
)


def bedrock_client():
    # Credentials come from the shared AWS profile or IAM role.
    return boto3.client(
        "bedrock-runtime",
        region_name=os.getenv("AWS_DEFAULT_REGION", "us-east-2"),
        config=Config(
            connect_timeout=10,
            read_timeout=180,
            retries={"mode": "standard", "max_attempts": 3},
        ),
    )


def tool_schema(output_type: type[BaseModel]) -> dict:
    """Pydantic's schema without $ref links, which Bedrock tools do not accept."""
    schema = output_type.model_json_schema()
    definitions = schema.get("$defs", {})

    def expand(value):
        if isinstance(value, list):
            return [expand(item) for item in value]
        if not isinstance(value, dict):
            return value
        if "$ref" in value:
            return expand(definitions[value["$ref"].split("/")[-1]])
        return {
            # A field may itself be named "title", so keep every property name.
            key: {name: expand(field) for name, field in item.items()}
            if key == "properties"
            else expand(item)
            for key, item in value.items()
            if key not in {"$defs", "title"}
        }

    expanded = expand(schema)
    return {
        key: expanded[key]
        for key in ("type", "properties", "required")
        if key in expanded
    }


def repair_containers(value, schema: dict):
    """Decode lists and objects that the model sent as JSON text.

    Only fields that must be a list or object are touched. Text is never
    changed, and Pydantic still checks everything afterwards.
    """
    expected = schema.get("type")
    if isinstance(value, str) and expected in {"array", "object"}:
        try:
            decoded = json.loads(value)
        except ValueError:
            return value
        if isinstance(decoded, list if expected == "array" else dict):
            value = decoded
    if expected == "array" and isinstance(value, list):
        return [repair_containers(item, schema.get("items", {})) for item in value]
    if expected == "object" and isinstance(value, dict):
        fields = schema.get("properties", {})
        return {k: repair_containers(v, fields.get(k, {})) for k, v in value.items()}
    return value


@dataclass
class BedrockAgent[Output: BaseModel]:
    name: str
    instructions: str
    output_type: type[Output]

    def run(self, prompt: str) -> Output:
        """Ask once; if the result does not fit the schema, ask once more."""
        schema = tool_schema(self.output_type)
        try:
            return self._ask(prompt, schema)
        except ValidationError as error:
            # Name the wrong fields, but never log what the model wrote.
            problems = [
                {"field": ".".join(map(str, item["loc"])), "error": item["type"]}
                for item in error.errors(include_input=False, include_url=False)
            ]
            print(f"[query quest] {self.name}: invalid result, retrying {problems}")
        return self._ask(
            f"{prompt}\nYour previous result failed schema validation. Correct these "
            f"fields: {json.dumps(problems)}. Return a complete result matching "
            "submit_result; preserve the supplied evidence and source IDs.",
            schema,
        )

    def _ask(self, prompt: str, schema: dict) -> Output:
        response = bedrock_client().converse(
            modelId=model_id(),
            system=[{"text": self.instructions + FORMAT_RULES}],
            messages=[{"role": "user", "content": [{"text": prompt}]}],
            inferenceConfig={
                "maxTokens": positive_int("QUERY_QUEST_MAX_TOKENS", 4096),
                "temperature": 0,
            },
            toolConfig={
                "tools": [
                    {
                        "toolSpec": {
                            "name": "submit_result",
                            "description": "Submit the completed structured result.",
                            "inputSchema": {"json": schema},
                        }
                    }
                ],
                "toolChoice": {"tool": {"name": "submit_result"}},
            },
        )
        usage = response.get("usage", {})
        print(
            f"[query quest] {self.name}: input={usage.get('inputTokens', '?')} "
            f"output={usage.get('outputTokens', '?')}"
        )
        # "max_tokens" here means the answer was cut off and must not be used.
        if response.get("stopReason") != "tool_use":
            raise ValueError(f"{self.name} stopped early: {response.get('stopReason')}")
        calls = [
            block["toolUse"]
            for block in response["output"]["message"]["content"]
            if "toolUse" in block
        ]
        if len(calls) != 1 or calls[0]["name"] != "submit_result":
            raise ValueError(f"{self.name} returned an unexpected result.")
        return self.output_type.model_validate(
            repair_containers(calls[0]["input"], schema)
        )
