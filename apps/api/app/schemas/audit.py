import uuid
from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import BaseModel


class AuditEventResponse(BaseModel):
    id: uuid.UUID
    timestamp: datetime
    organization_id: Optional[uuid.UUID]
    user_id: Optional[uuid.UUID]
    project_id: Optional[uuid.UUID]
    action: str
    resource_type: Optional[str]
    resource_id: Optional[str]
    result: str
    source_ip: Optional[str]
    event_metadata: Optional[Dict[str, Any]]

    model_config = {"from_attributes": True}
