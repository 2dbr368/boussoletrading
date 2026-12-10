from .base import Broker


def make_broker(kind: str, exchange: str = "okx", testnet: bool = True, authenticated: bool = False) -> Broker:
    if kind == "ccxt":
        from .ccxt_broker import CcxtBroker
        return CcxtBroker(exchange, testnet=testnet, authenticated=authenticated)
    if kind == "mt5":
        from .mt5_broker import Mt5Broker
        return Mt5Broker()
    raise ValueError(f"broker inconnu: {kind}")


__all__ = ["Broker", "make_broker"]
