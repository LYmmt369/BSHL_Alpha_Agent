import unittest

from bshl.platform import (Capabilities, GenericRESTSpec, normalize_ccxt_ohlcv,
                           normalize_symbol)


class PlatformTests(unittest.TestCase):
    def test_capabilities_validation(self):
        caps = Capabilities(venue="any", markets=("crypto_contract",),
                            timeframes=("4h", "1d"), can_trade=True,
                            supports_short=True, supports_leverage=True,
                            max_leverage=20)
        self.assertEqual(caps.max_leverage, 20)
        with self.assertRaises(ValueError):
            Capabilities(venue="x", markets=("nope",), timeframes=("1d",))
        with self.assertRaises(ValueError):
            Capabilities(venue="x", markets=("stock",),
                         timeframes=("1d",), supports_leverage=True)

    def test_generic_rest_spec(self):
        spec = GenericRESTSpec(
            base_url="https://data-api.binance.vision",
            klines_path="/api/v3/klines",
            timeframe_labels={"1d": "1d"})
        self.assertEqual(spec.venue_symbol("btc", "usdt"), "BTCUSDT")
        self.assertEqual(spec.venue_timeframe("1d"), "1d")
        with self.assertRaises(ValueError):
            spec.venue_timeframe("7d")

    def test_normalize_symbol(self):
        self.assertEqual(normalize_symbol("BTCUSDT"), "BTC/USDT")
        self.assertEqual(normalize_symbol("eth-usd"), "ETH/USD")
        self.assertEqual(normalize_symbol("SOL/USDT"), "SOL/USDT")
        with self.assertRaises(ValueError):
            normalize_symbol("XYZABC")

    def test_normalize_ccxt_ohlcv(self):
        rows = [[1700000000000, "100", "110", "90", "105", "1.5"],
                [1700086400000, "105", "115", "95", "110", "2"],
                [1700172800000, "110", "120", "100", "115", "3"]]
        bars = normalize_ccxt_ohlcv(rows)
        self.assertEqual(len(bars), 3)
        self.assertEqual(bars[0].close, 105.0)
        with self.assertRaises(ValueError):
            normalize_ccxt_ohlcv(list(reversed(rows)))


if __name__ == "__main__":
    unittest.main()
