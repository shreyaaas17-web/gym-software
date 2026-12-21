from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class InvoiceOut(BaseModel):
    invoice_id: str
    invoice_number: str
    payment_id: str
    billed_to_name: str
    billed_to_email: str
    description: str
    amount: Decimal
    currency: str
    issued_at: datetime

    model_config = ConfigDict(from_attributes=True)
