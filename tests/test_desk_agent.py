"""Screen agent: confirmation, panel protection and takeover, with a fake Claude and desktop."""

import threading
import unittest
from types import SimpleNamespace as NS
from unittest import mock

from speed_x.core import desk_agent as module
from speed_x.core import meta


def call(name, **args):
    return NS(stop_reason="tool_use", content=[NS(type="tool_use", id="t", name=name, input=args)])


def click(x, y, label="Reload", risky=False):
    return call("click", x=x, y=y, button="left", double=False, label=label, risky=risky)


DONE = NS(stop_reason="end_turn", content=[NS(type="text", text="All done.")])


class AgentTests(unittest.TestCase):
    def run_task(self, replies, allow=None, pointers=None, zone=None):
        agent, shown = module.DeskAgent(), []
        agent.task, agent.zone = "test", zone

        def show(event, **payload):
            shown.append((payload.get("status", event), payload.get("label")))
            if payload.get("status") == "confirming":
                threading.Timer(0.05, agent.answer, [allow]).start()

        client = mock.MagicMock()
        client.with_options.return_value.beta.messages.create.side_effect = replies
        where = iter(pointers or [])
        with mock.patch.object(module, "deskdive") as desk, mock.patch.object(
            module.cloud_llm, "_get_client", return_value=client
        ), mock.patch.object(module.events, "emit", show), mock.patch.object(
            module, "pointer", lambda: next(where, (0, 0))
        ), mock.patch.object(module.context_engine, "front_app_hint", None):
            desk.observe.return_value = (b"jpeg", (1000, 500))
            agent._run()
        return desk, shown

    def test_clicks_in_screenshot_pixels(self):
        desk, shown = self.run_task([click(250, 250), DONE])
        self.assertEqual(
            desk.act.call_args[0][0]["click"]["target"], {"point": {"x": 0.25, "y": 0.5}}
        )
        self.assertEqual(shown[-1], ("done", "All done."))

    def test_risky_click_waits_and_refusal_stops(self):
        desk, shown = self.run_task([click(1, 1, label="Send")], allow=False)
        desk.act.assert_not_called()
        self.assertEqual(shown[-1][0], "stopped")
        desk, _ = self.run_task([click(1, 1, risky=True), DONE], allow=True)
        desk.act.assert_called_once()

    def test_stop_right_after_allow_does_not_act(self):
        real = module.DeskAgent._settle

        def settle(agent):
            if agent._allowed:
                agent.stop()
            real(agent)

        with mock.patch.object(module.DeskAgent, "_settle", settle):
            desk, shown = self.run_task([click(1, 1, risky=True), DONE], allow=True)
        desk.act.assert_not_called()
        self.assertEqual(shown[-1], ("stopped", "Stopped."))

    def test_never_clicks_the_panel(self):
        desk, _ = self.run_task([click(900, 100), DONE], zone=[0.7, 0.0, 1.0, 1.0])
        desk.act.assert_not_called()

    def test_moving_the_mouse_stops_it(self):
        desk, shown = self.run_task([click(1, 1)], pointers=[(0, 0), (0, 0), (0, 0), (500, 500)])
        desk.act.assert_not_called()
        self.assertIn("moved the mouse", shown[-1][1])

    def test_phrase(self):
        found = meta.match("do this: open a new tab and search for flights")[0]
        self.assertEqual((found.domain, found.action), ("desktop", "task"))
        self.assertEqual(found.params["task"], "open a new tab and search for flights")


if __name__ == "__main__":
    unittest.main()
