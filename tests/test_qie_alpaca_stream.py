import json
import unittest

from _load import load


stream = load("qie-paper", "alpaca_stream")
config = load("qie-paper", "config")


class AlpacaStreamTests(unittest.TestCase):
    def test_auth_subscribe_and_trade_listen_frames_are_exact(self):
        credentials = config.Credentials("paper-id", "paper-secret")
        auth = json.loads(stream.market_auth_frame(credentials))
        self.assertEqual(auth["action"], "auth")
        self.assertEqual(json.loads(stream.market_subscribe_frame(("SPY",)))["bars"], ["SPY"])
        self.assertEqual(json.loads(stream.trade_updates_listen_frame())["data"]["streams"],
                         ["trade_updates"])
        with self.assertRaises(stream.StreamProtocolError):
            stream.open_socket("wss://api.alpaca.markets/stream")

    def test_market_bar_and_control_parsing(self):
        controls, bars = stream.parse_market_frame(json.dumps([
            {"T": "subscription", "bars": ["SPY"]},
            {"T": "b", "S": "SPY", "t": "2026-12-01T15:00:00Z",
             "o": 100, "h": 101, "l": 99, "c": 100.5,
             "v": 1000, "n": 50, "vw": 100.2},
        ]))
        self.assertEqual(len(controls), 1)
        self.assertEqual(bars[0].symbol, "SPY")
        self.assertEqual(stream.validate_trade_control_frame(json.dumps({
            "stream": "authorization", "data": {"status": "authorized"},
        })), "authorization")
        self.assertEqual(stream.validate_trade_control_frame(json.dumps({
            "stream": "listening", "data": {"streams": ["trade_updates"]},
        })), "listening")

    def test_invalid_bar_and_subscription_fail_closed(self):
        with self.assertRaises(stream.StreamProtocolError):
            stream.market_subscribe_frame(tuple("S%02d" % index for index in range(26)))
        with self.assertRaises(stream.StreamProtocolError):
            stream.parse_market_frame('[{"T":"b","S":"SPY"}]')
        with self.assertRaises(stream.StreamProtocolError):
            stream.validate_trade_control_frame(
                '{"stream":"authorization","data":{"status":"unauthorized"}}'
            )


if __name__ == "__main__":
    unittest.main()
