import json
from pathlib import Path
import pytest
import jsonschema


def test_commission_freshness_has_explicit_positive_integer_schema_without_default():
    schema = json.loads(Path('config/schema.json').read_text())['properties']['runtime']['properties']
    field = schema['commission_max_age_ns']
    assert 'default' not in field
    jsonschema.validate(1, field)
    for invalid in [0, -1, True, '1', None, 1.5]:
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate(invalid, field)
