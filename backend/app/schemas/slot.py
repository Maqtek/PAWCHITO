from datetime import datetime

from pydantic import BaseModel


class SlotOut(BaseModel):
    slot_start: datetime
    slot_end: datetime
