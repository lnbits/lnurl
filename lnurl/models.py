from __future__ import annotations

import math
from abc import ABC
from typing import Optional, Union

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from .exceptions import LnurlResponseException
from .types import (
    CallbackUrl,
    CiphertextBase64,
    InitializationVectorBase64,
    LightningInvoice,
    LightningNodeUri,
    # Lnurl,
    LnurlPayMetadata,
    LnurlPaySuccessActionTag,
    LnurlResponseTag,
    LnurlStatus,
    Lud17PayLink,
    Lud25WithdrawLink,
    Max144Str,
    MilliSatoshi,
    Url,
)


class LnurlBaseModel(BaseModel):
    model_config = ConfigDict(
        use_enum_values=True,
        extra="forbid",
    )

    def dict(self, *args, **kwargs):
        kwargs.setdefault("mode", "json")
        kwargs.setdefault("exclude_none", True)
        return self.model_dump(*args, **kwargs)

    def json(self, *args, **kwargs):
        kwargs.setdefault("exclude_none", True)
        return self.model_dump_json(*args, **kwargs)


class LnurlPayRouteHop(LnurlBaseModel):
    nodeId: str
    channelUpdate: str


class LnurlPaySuccessAction(LnurlBaseModel, ABC):
    tag: LnurlPaySuccessActionTag


class MessageAction(LnurlPaySuccessAction):
    tag: LnurlPaySuccessActionTag = LnurlPaySuccessActionTag.message
    message: Max144Str


class UrlAction(LnurlPaySuccessAction):
    tag: LnurlPaySuccessActionTag = LnurlPaySuccessActionTag.url
    url: Url
    description: Max144Str


# LUD-10: Add support for AES encrypted messages in payRequest.
class AesAction(LnurlPaySuccessAction):
    tag: LnurlPaySuccessActionTag = LnurlPaySuccessActionTag.aes
    description: Max144Str
    ciphertext: CiphertextBase64
    iv: InitializationVectorBase64


class LnurlResponseModel(LnurlBaseModel):
    @property
    def ok(self) -> bool:
        return True


class LnurlErrorResponse(LnurlResponseModel):
    status: LnurlStatus = LnurlStatus.error
    reason: str

    @property
    def error_msg(self) -> str:
        return self.reason

    @property
    def ok(self) -> bool:
        return False


class LnurlSuccessResponse(LnurlResponseModel):
    status: LnurlStatus = LnurlStatus.ok


# LUD-25 (draft): `LNURLcash` withdrawSuccessResponse extension, for rotate/split/merge.
class LnurlWithdrawSuccessResponse(LnurlSuccessResponse):
    k1: Optional[str] = Field(default=None, description="LUD-25: newly minted bearer secret.")
    signature: Optional[str] = Field(default=None, description="LUD-25: recoverable signature for the new note.")
    change: Optional[str] = Field(default=None, description="LUD-25: note carrying the remainder, after a split.")
    changeSignature: Optional[str] = Field(default=None, description="LUD-25: signature for `change`, iff present.")


# LUD-21: verify base spec.
class LnurlPayVerifyResponse(LnurlSuccessResponse):
    pr: LightningInvoice = Field(description="Payment request")
    settled: bool = Field(description="Settled status of the payment")
    preimage: Optional[str] = Field(default=None, description="Preimage of the payment")


# LUD-04: auth base spec.
class LnurlAuthResponse(LnurlResponseModel):
    tag: LnurlResponseTag = LnurlResponseTag.login
    callback: CallbackUrl
    k1: str


# LUD-2: channelRequest base spec.
class LnurlChannelResponse(LnurlResponseModel):
    tag: LnurlResponseTag = LnurlResponseTag.channelRequest
    uri: LightningNodeUri
    callback: CallbackUrl
    k1: str


# LUD-07: hostedChannelRequest base spec.
class LnurlHostedChannelResponse(LnurlResponseModel):
    tag: LnurlResponseTag = LnurlResponseTag.hostedChannelRequest
    uri: LightningNodeUri
    k1: str
    alias: Optional[str] = None


# LUD-23: addressRequest base spec.
class LnurlAddressRequestResponse(LnurlResponseModel):
    tag: LnurlResponseTag = LnurlResponseTag.addressRequest
    callback: CallbackUrl
    k1: str
    description: Optional[str] = None


# LUD-18: Payer identity in payRequest protocol.
class LnurlPayResponsePayerDataOption(LnurlBaseModel):
    mandatory: bool


class LnurlPayResponsePayerDataOptionAuth(LnurlPayResponsePayerDataOption):
    k1: str


class LnurlPayResponsePayerDataExtra(LnurlBaseModel):
    name: str
    field: LnurlPayResponsePayerDataOption


class LnurlPayResponsePayerData(LnurlBaseModel):
    name: Optional[LnurlPayResponsePayerDataOption] = None
    pubkey: Optional[LnurlPayResponsePayerDataOption] = None
    identifier: Optional[LnurlPayResponsePayerDataOption] = None
    email: Optional[LnurlPayResponsePayerDataOption] = None
    auth: Optional[LnurlPayResponsePayerDataOptionAuth] = None
    extras: Optional[list[LnurlPayResponsePayerDataExtra]] = None


class LnurlPayerDataAuth(LnurlBaseModel):
    key: str
    k1: str
    sig: str


class LnurlPayerData(LnurlBaseModel):
    name: Optional[str] = None
    pubkey: Optional[str] = None
    identifier: Optional[str] = None
    email: Optional[str] = None
    auth: Optional[LnurlPayerDataAuth] = None
    extras: Optional[dict] = None


class LnurlPayResponse(LnurlResponseModel):
    # Services keep adding top-level fields to the pay request as LUDs and extensions appear. Ignore
    # the ones this model does not know, so a new field does not make every payment to that service fail.
    model_config = ConfigDict(extra="ignore")

    tag: LnurlResponseTag = LnurlResponseTag.payRequest
    callback: CallbackUrl
    minSendable: MilliSatoshi = Field(gt=0)
    maxSendable: MilliSatoshi = Field(gt=0)
    metadata: LnurlPayMetadata
    # LUD-18: Payer identity in payRequest protocol.
    payerData: Optional[LnurlPayResponsePayerData] = None
    # Adds the optional comment_allowed field to the LnurlPayResponse
    # ref LUD-12: Comments in payRequest.
    commentAllowed: Optional[int] = None

    # NIP-57 Lightning Zaps
    allowsNostr: Optional[bool] = None
    nostrPubkey: Optional[str] = None

    # LUD-25 (draft): `LNURLcash` bearer note extension.
    withdrawLink: Optional[Lud25WithdrawLink] = Field(
        default=None, description="LUD-25: withdrawRequest for the bearer note minted by paying this callback."
    )

    @model_validator(mode="after")
    def max_less_than_min(self):
        if self.maxSendable < self.minSendable:
            raise ValueError("`maxSendable` cannot be less than `minSendable`.")
        return self

    @property
    def min_sats(self) -> int:
        return int(math.ceil(self.minSendable / 1000))

    @property
    def max_sats(self) -> int:
        return int(math.floor(self.maxSendable / 1000))

    def is_valid_amount(self, amount_msat: int) -> bool:
        return self.minSendable <= amount_msat <= self.maxSendable


class LnurlPayActionResponse(LnurlResponseModel):
    pr: LightningInvoice
    # LUD-9: successAction field for payRequest.
    successAction: Optional[Union[AesAction, MessageAction, UrlAction]] = None
    routes: list[list[LnurlPayRouteHop]] = []
    # LUD-11: Disposable and storeable payRequests.
    # If disposable is null, it should be interpreted as true.
    # so if SERVICE intends its LNURL links to be stored it must return disposable=False.
    disposable: Optional[bool] = Field(default=None, description="LUD-11: Disposable and storeable payRequests.")
    # LUD-21: verify base spec.
    verify: Optional[CallbackUrl] = Field(default=None, description="LUD-21: verify base spec.")


class LnurlWithdrawResponse(LnurlResponseModel):
    tag: LnurlResponseTag = LnurlResponseTag.withdrawRequest
    callback: CallbackUrl
    k1: str
    minWithdrawable: MilliSatoshi = Field(ge=0)
    maxWithdrawable: MilliSatoshi = Field(ge=0)
    defaultDescription: str = ""
    # LUD-14: balanceCheck: reusable withdrawRequests
    balanceCheck: Optional[CallbackUrl] = None
    currentBalance: Optional[MilliSatoshi] = None
    # LUD-19: Pay link discoverable from withdraw link.
    payLink: Lud17PayLink | None = None
    # LUD-25 (draft): `LNURLcash` bearer note extension.
    mintPubkey: Optional[str] = Field(
        default=None, description="LUD-25: 33-byte compressed secp256k1 pubkey (hex) for offline note verification."
    )

    @model_validator(mode="after")
    def max_less_than_min(self):
        if self.maxWithdrawable < self.minWithdrawable:
            raise ValueError("`maxWithdrawable` cannot be less than `minWithdrawable`.")
        return self

    # LUD-08: Fast withdrawRequest.
    @property
    def fast_withdraw_query(self) -> str:
        return "&".join([f"{k}={v}" for k, v in self.dict().items()])

    @property
    def min_sats(self) -> int:
        return int(math.ceil(self.minWithdrawable / 1000))

    @property
    def max_sats(self) -> int:
        return int(math.floor(self.maxWithdrawable / 1000))

    def is_valid_amount(self, amount: int) -> bool:
        return self.minWithdrawable <= amount <= self.maxWithdrawable


def is_pay_action_response(data: dict) -> bool:
    # LUD-06: LnurlPayActionResponse is identified by just the presence of "pr".
    # "routes" is specified as required in the spec as empty array;
    # some services falsely omit it, so we are only checking for "pr".
    return "pr" in data


class LnurlResponse:

    @staticmethod
    def from_dict(data: dict) -> LnurlResponseModel:
        tag = data.get("tag")

        # drop status field from all responses with a tag
        # some services return `status` in responses with a tag
        if tag or is_pay_action_response(data):
            data.pop("status", None)

        try:
            if tag == "channelRequest":
                return LnurlChannelResponse(**data)
            elif tag == "hostedChannelRequest":
                return LnurlHostedChannelResponse(**data)
            elif tag == "payRequest":
                return LnurlPayResponse(**data)
            elif tag == "withdrawRequest":
                return LnurlWithdrawResponse(**data)
            elif tag == "addressRequest":
                return LnurlAddressRequestResponse(**data)
            elif is_pay_action_response(data):
                return LnurlPayActionResponse(**data)

        except ValidationError as exc:
            raise LnurlResponseException(str(exc)) from exc

        status = data.get("status")
        if status is None or status == "":
            raise LnurlResponseException("Expected Success or Error response. But no `status` given.")

        # some services return `status` in lowercase, but spec says upper
        status = status.upper()

        if status == "OK":
            # LUD-25 (draft): rotate/split/merge responses carry a new `k1` (and possibly `change`).
            cash_fields = {k: data[k] for k in ("k1", "signature", "change", "changeSignature") if k in data}
            if cash_fields:
                try:
                    return LnurlWithdrawSuccessResponse(status=LnurlStatus.ok, **cash_fields)
                except ValidationError as exc:
                    raise LnurlResponseException(str(exc)) from exc
            return LnurlSuccessResponse(status=LnurlStatus.ok)

        if status == "ERROR":
            return LnurlErrorResponse(status=LnurlStatus.error, reason=data.get("reason", "Unknown error"))

        # if we reach here, it's an unknown response
        raise LnurlResponseException(f"Unknown response: {data}")
