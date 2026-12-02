import json
import os
import unittest
from pathlib import Path

from pydantic import ValidationError

from src.integrations.foundry import CharacterExport

STARFORGE_ROOT = Path(os.environ.get("STARFORGE_ROOT") or Path(__file__).resolve().parents[2] / "starforge")


@unittest.skipUnless((STARFORGE_ROOT / "schemas/character-export-v1.json").is_file(), "Starforge checkout required")
class CharacterExportTests(unittest.TestCase):
    def test_published_schema_matches_client_model(self):
        schema = json.loads((STARFORGE_ROOT / "schemas/character-export-v1.json").read_text())
        self.assertEqual(schema.pop("$schema"), "https://json-schema.org/draft/2020-12/schema")
        self.assertEqual(schema, CharacterExport.model_json_schema())

    def test_example_preserves_conditional_modifiers(self):
        data = (STARFORGE_ROOT / "examples/character-export-v1.json").read_bytes()
        export = CharacterExport.model_validate_json(data)
        conditional = export.statistics.skills["athletics"].modifiers[-1]
        self.assertTrue(conditional.ignored)
        self.assertFalse(conditional.enabled)
        self.assertEqual(conditional.predicate, ["action:force-open", "action:force-open:prying"])

    def test_rejects_incompatible_version(self):
        value = json.loads((STARFORGE_ROOT / "examples/character-export-v1.json").read_bytes())
        value["schemaVersion"] = 2
        with self.assertRaises(ValidationError):
            CharacterExport.model_validate(value)
