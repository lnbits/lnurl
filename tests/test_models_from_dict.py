import json
from base64 import b64encode

import pytest

from lnurl import (
    AesAction,
    LnurlAddressRequestResponse,
    LnurlErrorResponse,
    LnurlPayActionResponse,
    LnurlPayResponse,
    LnurlPaySuccessAction,
    LnurlPaySuccessActionTag,
    LnurlResponse,
    LnurlSuccessResponse,
    LnurlWithdrawResponse,
    LnurlWithdrawSuccessResponse,
)
from lnurl.exceptions import LnurlResponseException


class TestLnurlResponse:
    pay_res = json.loads(
        r'{"tag":"payRequest","metadata":"[[\"text/plain\",\"lorem ipsum blah blah\"]]",'
        '"callback":"https://lnurl.bigsun.xyz/lnurl-pay/callback/","maxSendable":300980,'
        '"minSendable":100980}'
    )  # noqa
    pay_res_invalid = json.loads(r'{"tag":"payRequest","metadata":"[\"text\"\"plain\"]"}')
    withdraw_res = json.loads(
        '{"tag":"withdrawRequest","k1":"c67a8aa61f7c6cd457058916356ca80f5bfd00fa78ac2c1b3157391c2e9787de",'
        '"callback":"https://lnurl.bigsun.xyz/lnurl-withdraw/callback/?param1=1&param2=2",'
        '"maxWithdrawable":478980,"minWithdrawable":478980,"defaultDescription":"sample withdraw"}'
    )  # noqa
    address_request_res = json.loads(
        '{"tag":"addressRequest","k1":"c67a8aa61f7c6cd457058916356ca80f5bfd00fa78ac2c1b3157391c2e9787de",'
        '"callback":"https://lnurl.bigsun.xyz/lnurl-addressrequest/callback/",'
        '"description":"Share your Lightning address with SERVICE"}'
    )  # noqa
    pay_res_action_aes = {
        "pr": (
            "lnbc1pvjluezsp5zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zyg3zygspp5qqqsyqcyq5rqwzqfqqq"
            "syqcyq5rqwzqfqqqsyqcyq5rqwzqfqypqdpl2pkx2ctnv5sxxmmwwd5kgetjypeh2ursdae8g6twvus8g6rfwvs8q"
            "un0dfjkxaq9qrsgq357wnc5r2ueh7ck6q93dj32dlqnls087fxdwk8qakdyafkq3yap9us6v52vjjsrvywa6rt52c"
            "m9r9zqt8r2t7mlcwspyetp5h2tztugp9lfyql"
        ),
        "routes": [],
        "successAction": {
            "tag": "aes",
            "description": "your will receive a secret message",
            "iv": b64encode(bytes(16)),
            "ciphertext": b64encode(bytes(32)),
        },
    }

    def test_error(self):
        res = LnurlResponse.from_dict({"status": "error", "reason": "error details..."})
        assert isinstance(res, LnurlErrorResponse)
        assert not res.ok
        assert res.error_msg == "error details..."

    def test_success(self):
        res = LnurlResponse.from_dict({"status": "OK"})
        assert isinstance(res, LnurlSuccessResponse)
        assert res.ok

    def test_unknown(self):
        with pytest.raises(LnurlResponseException):
            LnurlResponse.from_dict({"status": "unknown"})

    def test_pay(self):
        res = LnurlResponse.from_dict(self.pay_res)
        assert isinstance(res, LnurlPayResponse)
        assert res.ok
        assert res.max_sats == 300
        assert res.min_sats == 101
        assert res.metadata == '[["text/plain","lorem ipsum blah blah"]]'
        assert res.metadata.list() == [("text/plain", "lorem ipsum blah blah")]
        assert not res.metadata.images
        assert res.metadata.text == "lorem ipsum blah blah"
        assert res.metadata.h == "d824d0ea606c5a9665279c31cf185528a8df2875ea93f1f75e501e354b33e90a"

    def test_pay_ignores_unknown_fields(self):
        res = LnurlResponse.from_dict({**self.pay_res, "ownershipVerify": "https://lnurl.bigsun.xyz/ownership"})
        assert isinstance(res, LnurlPayResponse)
        assert "ownershipVerify" not in res.dict()

    def test_pay_with_unknown_fields_is_still_validated(self):
        with pytest.raises(LnurlResponseException, match="cannot be less than"):
            LnurlResponse.from_dict(
                {**self.pay_res, "minSendable": 400000, "ownershipVerify": "https://lnurl.bigsun.xyz/ownership"}
            )

    def test_pay_invalid_metadata(self):
        with pytest.raises(LnurlResponseException):
            LnurlResponse.from_dict(self.pay_res_invalid)

    # LUD-10
    def test_pay_action_aes(self):
        res = LnurlResponse.from_dict(self.pay_res_action_aes)
        assert isinstance(res, LnurlPayActionResponse)
        assert isinstance(res.successAction, AesAction)
        assert isinstance(res.successAction, LnurlPaySuccessAction)
        assert res.ok
        assert res.successAction
        assert LnurlPaySuccessActionTag.aes.value == res.successAction.tag
        assert res.successAction.description == "your will receive a secret message"
        assert len(res.successAction.iv) == 24
        assert len(res.successAction.ciphertext) == 44

    def test_withdraw(self):
        res = LnurlResponse.from_dict(self.withdraw_res)
        assert isinstance(res, LnurlWithdrawResponse)
        assert res.ok
        assert res.maxWithdrawable == 478980
        assert res.max_sats == 478
        assert res.min_sats == 479

    # LUD-23
    def test_address_request(self):
        res = LnurlResponse.from_dict(self.address_request_res)
        assert isinstance(res, LnurlAddressRequestResponse)
        assert res.ok
        assert res.tag == "addressRequest"
        assert res.callback.host == "lnurl.bigsun.xyz"
        assert res.description == "Share your Lightning address with SERVICE"

    # LUD-25 (draft): `LNURLcash` bearer note extension.
    def test_cash_rotate_response(self):
        res = LnurlResponse.from_dict({"status": "OK", "k1": "new-bearer-k1"})
        assert isinstance(res, LnurlWithdrawSuccessResponse)
        assert res.ok
        assert res.k1 == "new-bearer-k1"
        assert res.signature is None

    def test_cash_split_response(self):
        res = LnurlResponse.from_dict(
            {"status": "OK", "k1": "new-k1", "signature": "aa", "change": "change-k1", "changeSignature": "bb"}
        )
        assert isinstance(res, LnurlWithdrawSuccessResponse)
        assert res.ok
        assert res.k1 == "new-k1"
        assert res.change == "change-k1"
        assert res.changeSignature == "bb"

    def test_cash_melt_response_is_plain_success(self):
        # a melt (k1 + pr) response has no k1 in the withdrawSuccessResponse, still a plain LnurlSuccessResponse
        res = LnurlResponse.from_dict({"status": "OK"})
        assert isinstance(res, LnurlSuccessResponse)
        assert not isinstance(res, LnurlWithdrawSuccessResponse)
