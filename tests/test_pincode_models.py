"""Test suite for the PIN-code Pydantic model."""

import pytest
from pydantic import ValidationError

from model.pincode_model import PincodeRecord


class TestPincodeRecord:
    """Tests for PincodeRecord construction and serialization."""

    @pytest.fixture
    def record_data(self):
        return {
            "circlename": "Telangana Circle",
            "regionname": "Hyderabad Region",
            "divisionname": "Adilabad Division",
            "officename": "Kothimir B.O",
            "pincode": "504273",
            "officetype": "BO",
            "delivery": "Delivery",
            "district": "KUMURAM BHEEM ASIFABAD",
            "statename": "TELANGANA",
            "latitude": "19.3638689",
            "longitude": "79.5376658",
        }

    def test_valid_record_preserves_leading_zero(self, record_data):
        record_data["pincode"] = "050001"

        record = PincodeRecord(**record_data)

        assert record.pincode == "050001"
        assert record.officename == "Kothimir B.O"

    def test_model_dump_contains_all_fields(self, record_data):
        record = PincodeRecord(**record_data)

        dumped = record.model_dump()

        assert dumped == record_data

    def test_missing_required_field_raises_validation_error(self, record_data):
        del record_data["pincode"]

        with pytest.raises(ValidationError):
            PincodeRecord(**record_data)
