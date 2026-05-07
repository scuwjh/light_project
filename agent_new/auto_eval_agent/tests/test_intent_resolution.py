import unittest

from pydantic import ValidationError

import single_judge_agent as sja


class _FakeStructuredLLM:
    def __init__(self, schema, file_choice, prompt_choice):
        self._schema = schema
        self._file_choice = file_choice
        self._prompt_choice = prompt_choice

    def invoke(self, _prompt):
        return self._schema(file=self._file_choice, prompt_key=self._prompt_choice)


class _FakeModel:
    def __init__(self, file_choice, prompt_choice):
        self._file_choice = file_choice
        self._prompt_choice = prompt_choice
        self.last_schema = None
        self.last_strict = None

    def with_structured_output(self, schema, strict=False):
        self.last_schema = schema
        self.last_strict = strict
        return _FakeStructuredLLM(schema, self._file_choice, self._prompt_choice)


class IntentResolutionTests(unittest.TestCase):
    def test_build_intent_schema_validates_literal(self):
        schema = sja._build_intent_schema(["a.txt", "b.txt"], ["require_dob"])
        instance = schema(file="a.txt", prompt_key="require_dob")
        self.assertEqual(instance.file, "a.txt")

        with self.assertRaises(ValidationError):
            schema(file="c.txt", prompt_key="require_dob")

    def test_resolve_intent_uses_structured_output(self):
        files = ["a.txt", "b.txt"]
        prompt_keys = ["require_dob", "rush_order"]
        model = _FakeModel("b.txt", "rush_order")

        result = sja._resolve_intent("test query", files, prompt_keys, model)

        self.assertEqual(
            result, {"selected_file": "b.txt", "prompt_key": "rush_order"}
        )
        self.assertTrue(model.last_strict)
        self.assertTrue(issubclass(model.last_schema, sja.BaseModel))


if __name__ == "__main__":
    unittest.main()
