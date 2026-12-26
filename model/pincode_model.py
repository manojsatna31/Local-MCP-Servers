from pydantic import BaseModel


class PincodeRecord(BaseModel):
    circlename: str
    regionname: str
    divisionname: str
    officename: str
    pincode: str
    officetype: str
    delivery: str
    district: str
    statename: str
    latitude: str
    longitude: str
