"""计费单位折算：用量报词元、费率按千词元时不能直接相乘。

上一版把 426 词元按「每词元 3.5 元」记成 1491 元，一次普通生成就顶掉一个项目的预算；
这里锁住折算口径，避免同类错数再回到账单。
"""

from decimal import Decimal

from app.domains.costs.constants import DEFAULT_UNIT_PRICES
from app.domains.costs.service import _unit_factor


def test_token_usage_conflicts_with_thousand_token_rate() -> None:
    assert _unit_factor("token", "tokens") == Decimal("0.001")
    assert _unit_factor("tokens", "1k_tokens") == Decimal("0.001")
    assert _unit_factor("tokens", "千词元") == Decimal("0.001")


def test_other_units_are_not_scaled() -> None:
    # 按次、按秒、按张的用量与词元无关，不能被顺手除以一千。
    assert _unit_factor("call", "call") == Decimal("1")
    assert _unit_factor("second", "second") == Decimal("1")
    assert _unit_factor("image", "image") == Decimal("1")
    assert _unit_factor("second", "1k_tokens") == Decimal("1")


def test_text_call_amount_matches_thousand_token_price() -> None:
    price = DEFAULT_UNIT_PRICES["text_generation"]
    amount = (price * 426 * _unit_factor("token", "tokens")).quantize(Decimal("0.0001"))
    assert amount == Decimal("1.4910")
