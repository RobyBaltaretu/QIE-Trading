import datetime
import json
import unittest

from _load import load


protocol = load("qie-paper", "alpaca_stream")
runtime = load("qie-paper", "stream_runtime")
supervisor = load("qie-paper", "stream_supervisor")
config = load("qie-paper", "config")
UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 12, 1, 15, tzinfo=UTC)


class FakeSocket:
    def __init__(self, frames):
        self.frames = list(frames)
        self.sent = []
        self.closed = False

    def recv(self):
        return self.frames.pop(0)

    def send(self, value):
        self.sent.append(json.loads(value))

    def close(self):
        self.closed = True


class StreamRuntimeTests(unittest.TestCase):
    def test_market_connection_authenticates_subscribes_and_delivers_bar(self):
        sock = FakeSocket([
            '[{"T":"success","msg":"connected"}]',
            '[{"T":"success","msg":"authenticated"}]',
            '[{"T":"subscription","bars":["SPY"]}]',
            '[{"T":"b","S":"SPY","t":"2026-12-01T15:00:00Z",'
            '"o":100,"h":101,"l":99,"c":100.5,"v":1000,"n":50,"vw":100.2}]',
        ])
        bars = []
        stops = iter((False, True))
        result = runtime.run_market_connection(
            config.Credentials("id", "secret"), ("SPY",), bars.append,
            lambda: next(stops), lambda url: sock, protocol, supervisor, lambda: NOW,
        )
        self.assertEqual(result.bars_processed, 1)
        self.assertEqual(bars[0].symbol, "SPY")
        self.assertTrue(sock.closed)
        self.assertEqual(sock.sent[1], {"action": "subscribe", "bars": ["SPY"]})

    def test_market_gap_is_repaired_before_connection_continues(self):
        sock = FakeSocket([
            '[{"T":"success","msg":"connected"}]',
            '[{"T":"success","msg":"authenticated"}]',
            '[{"T":"subscription","bars":["SPY"]}]',
            '[{"T":"b","S":"SPY","t":"2026-12-01T15:00:00Z",'
            '"o":100,"h":101,"l":99,"c":100.5,"v":1000,"n":50,"vw":100.2}]',
            '[{"T":"b","S":"SPY","t":"2026-12-01T15:02:00Z",'
            '"o":100,"h":101,"l":99,"c":100.5,"v":1000,"n":50,"vw":100.2}]',
        ])
        bars, gaps = [], []
        stops = iter((False, False, True))
        def repair(bar, pending):
            bars.append(bar)
            gaps.extend(pending)
            return True

        result = runtime.run_market_connection(
            config.Credentials("id", "secret"), ("SPY",), bars.append,
            lambda: next(stops), lambda url: sock, protocol, supervisor, lambda: NOW,
            on_gap=repair,
        )
        self.assertEqual(result.bars_processed, 2)
        expected = int(datetime.datetime(2026, 12, 1, 15, 1, tzinfo=UTC).timestamp() // 60)
        self.assertEqual(gaps, [("SPY", expected, expected)])
        self.assertEqual(result.supervisor_state.open_gaps, ())

    def test_trade_connection_never_interprets_payload_itself(self):
        update = '{"stream":"trade_updates","data":{"event":"new"}}'
        sock = FakeSocket([
            '{"stream":"authorization","data":{"status":"authorized"}}',
            '{"stream":"listening","data":{"streams":["trade_updates"]}}',
            update,
        ])
        received = []
        stops = iter((False, True))
        count = runtime.run_trade_connection(
            config.Credentials("id", "secret"), received.append,
            lambda: next(stops), lambda url: sock, protocol,
        )
        self.assertEqual((count, received), (1, [update]))
        self.assertTrue(sock.closed)

    def test_supervisor_uses_bounded_backoff_and_retry_budget(self):
        delays = []
        failures = []
        with self.assertRaises(runtime.StreamRuntimeError):
            runtime.supervise(
                lambda: (_ for _ in ()).throw(ConnectionError("offline")),
                lambda: False, delays.append,
                lambda exc, count, delay: failures.append((count, delay)),
                maximum_failures=3,
            )
        self.assertEqual(delays, [2, 4])
        self.assertEqual(failures, [(1, 2), (2, 4), (3, 8)])


if __name__ == "__main__":
    unittest.main()
