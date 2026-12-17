import unittest

from bshl.execution import (
    ExecutionGate, KillSwitch, Order, PaperVenue, confirmation_token,
)


class PaperVenueTests(unittest.TestCase):
    def test_buy_fill_with_costs(self):
        venue = PaperVenue(cash=10000, fee_bps=5, slippage_bps=5)
        fill = venue.submit(Order("TEST", "buy", 10), reference_price=100)
        self.assertTrue(fill.simulated)
        self.assertAlmostEqual(fill.price, 100.05)
        self.assertGreater(fill.fee, 0)
        self.assertEqual(venue.positions["TEST"], 10)

    def test_insufficient_cash_refused(self):
        venue = PaperVenue(cash=100)
        with self.assertRaises(ValueError):
            venue.submit(Order("TEST", "buy", 10), reference_price=100)

    def test_reduce_only_enforced(self):
        venue = PaperVenue(cash=10000)
        with self.assertRaises(ValueError):
            venue.submit(Order("TEST", "sell", 1, reduce_only=True),
                         reference_price=100)

    def test_limit_not_fillable(self):
        venue = PaperVenue(cash=10000)
        with self.assertRaises(ValueError):
            venue.submit(Order("TEST", "buy", 1, "limit", 90),
                         reference_price=100)


class FakeAdapter:
    def __init__(self):
        self.orders = []

    def place_order(self, order):
        self.orders.append(order)
        return {"placed": True}

    def cancel_all(self, symbol):
        return 0


class GateTests(unittest.TestCase):
    def setUp(self):
        self.order = Order("TEST", "buy", 1, leverage=3)
        self.adapter = FakeAdapter()

    def test_dry_run_default(self):
        gate = ExecutionGate(adapter=self.adapter)
        result = gate.execute(self.order)
        self.assertEqual(result["status"], "dry_run")
        self.assertEqual(self.adapter.orders, [])

    def test_live_requires_exact_confirmation(self):
        gate = ExecutionGate(adapter=self.adapter, dry_run=False)
        refused = gate.execute(self.order, human_confirmation="wrong")
        self.assertEqual(refused["status"], "refused")
        ok = gate.execute(
            self.order,
            human_confirmation=confirmation_token(self.order))
        self.assertEqual(ok["status"], "submitted")
        self.assertEqual(len(self.adapter.orders), 1)

    def test_confirmation_bound_to_order(self):
        other = Order("TEST", "buy", 2, leverage=3)
        self.assertNotEqual(confirmation_token(self.order),
                            confirmation_token(other))

    def test_kill_switch_blocks(self):
        switch = KillSwitch()
        switch.engage("test stop")
        gate = ExecutionGate(adapter=self.adapter, dry_run=False,
                             kill_switch=switch)
        result = gate.execute(
            self.order,
            human_confirmation=confirmation_token(self.order))
        self.assertEqual(result["status"], "refused")
        self.assertIn("kill switch", result["reason"])

    def test_no_adapter_refused(self):
        gate = ExecutionGate(dry_run=False)
        result = gate.execute(
            self.order,
            human_confirmation=confirmation_token(self.order))
        self.assertEqual(result["status"], "refused")

    def test_leverage_cap(self):
        gate = ExecutionGate(adapter=self.adapter, dry_run=False,
                             max_leverage=2)
        result = gate.execute(
            self.order,
            human_confirmation=confirmation_token(self.order))
        self.assertEqual(result["status"], "refused")


if __name__ == "__main__":
    unittest.main()
