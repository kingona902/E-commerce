from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

class Input(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
class Login(Input):
    code: str = Field(min_length=1,max_length=200)
class Empty(Input):
    pass
class Reset(Input):
    confirmation: Literal['RESET']
    expected_run_id: str
class ProductInput(Input):
    expected_version: int = Field(ge=1)
    name: str = Field(min_length=1,max_length=100)
    specification: str = Field(min_length=1,max_length=100)
    moq: int = Field(ge=1,le=1000000,strict=True)
    quote_policy: str = Field(min_length=1,max_length=200)
    usage: str = Field(min_length=1,max_length=1000)
class Brief(Input):
    target_customer: str = Field(min_length=1,max_length=500)
    channel: Literal['douyin','xiaohongshu']
    goal: str = Field(min_length=1,max_length=500)
    format: Literal['video','article']
class Generate(Input):
    product_version_id: str
    brief: Brief
    provider_mode: Literal['template','remote'] = 'template'
class Block(Input):
    type: Literal['copy','fact_ref','review_text']
    text: str = Field(default='',max_length=10000)
    fact_id: str | None = None
class ContentEdit(Input):
    expected_version: int = Field(ge=1)
    blocks: list[Block] = Field(min_length=1,max_length=30)
class Check(Input):
    content_version_id: str
class Approval(Input):
    review_id: str
    comment: str = Field(default='',max_length=1000)
class Publish(Input):
    content_version_id: str
    review_id: str
    channel: Literal['douyin','xiaohongshu']
    simulate_unknown: bool = False
class ConversationInput(Input):
    publication_id: str
class MessageInput(Input):
    client_message_id: str = Field(min_length=1,max_length=100)
    text: str = Field(min_length=1,max_length=2000)
    role: Literal['customer','human'] = 'customer'
    provider_mode: Literal['template','remote'] = 'template'
class Handoff(Input):
    action: Literal['takeover','resume','request']
    expected_version: int
class Capture(Input):
    contact_key: str = Field(pattern=r'^contact-demo-[a-zA-Z0-9-]{1,64}$')
    consent: bool
    summary: str = Field(min_length=1,max_length=2000)
    contact_verified: bool
    identity_name: str = Field(default='',max_length=100)
class Qualification(Input):
    expected_version: int
    valid: bool
    contact_verified: bool
    need_present: bool
    in_scope: bool
    reason: str = Field(min_length=1,max_length=1000)
class Consent(Input):
    consent: bool
    expected_version: int
class Complete(Input):
    expected_version: int
    note: str = Field(min_length=1,max_length=1000)
class DealInput(Input):
    amount_cents: int = Field(gt=0,le=1000000000,strict=True)
    signed_at: str = Field(pattern=r'^2026-12-0[1-8]$')
    note: str = Field(default='',max_length=1000)
class Void(Input):
    reason: str = Field(min_length=1,max_length=1000)
