import asyncio
import unittest
from routers.LYH_roadRelay import LYH_exchange, LYH_entries, LYH_expire, LYH_Ask, LYH_Road


class LYH_WindowTest(unittest.IsolatedAsyncioTestCase):
    async def asyncTearDown(self):
        for LYH_key, LYH_item in list(LYH_entries.items()):
            LYH_expire(LYH_key, LYH_item)

    async def test_LYH_scope(self):
        LYH_a = LYH_Ask(draft=8, key="f"*64, page="1"*36)
        LYH_b = LYH_a.model_copy(update={"page": "2"*36})
        LYH_lead = await LYH_exchange(1, LYH_a)
        self.assertEqual((await LYH_exchange(2, LYH_b))["mode"], "lead")
        self.assertEqual((await LYH_exchange(1, LYH_b.model_copy(update={"draft": 9})))["mode"], "lead")
        LYH_future = asyncio.create_task(LYH_exchange(1, LYH_b))
        await asyncio.sleep(0)
        self.assertFalse(LYH_future.done())
        LYH_data = LYH_Road(path=[(116.1,23.1),(116.11,23.11)], meters=1200, seconds=170)
        LYH_claim = LYH_a.model_copy(update={"lease":LYH_lead["lease"], "road":LYH_data})
        self.assertEqual((await LYH_exchange(1, LYH_claim.model_copy(update={"page": LYH_b.page})))["mode"], "ignored")
        await LYH_exchange(1, LYH_claim)
        self.assertEqual((await LYH_future)["road"], LYH_data)
        self.assertEqual((await LYH_exchange(1, LYH_a))["mode"], "direct")

    async def test_LYH_cancel_and_retry(self):
        LYH_a = LYH_Ask(draft=8, key="f"*64, page="1"*36)
        LYH_b = LYH_a.model_copy(update={"page":"2"*36})
        LYH_lead = await LYH_exchange(1, LYH_a)
        LYH_future = asyncio.create_task(LYH_exchange(1, LYH_b))
        await asyncio.sleep(0)
        await LYH_exchange(1, LYH_a.model_copy(update={"lease":LYH_lead["lease"]}))
        self.assertEqual((await LYH_future)["mode"],"direct")
        self.assertEqual((await LYH_exchange(1, LYH_b))["mode"], "lead")


if __name__ == "__main__":
    unittest.main()
