import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

import main


async def fake_agent_response(agent_id, topic, history):
    return {
        "message": f"{agent_id} response",
        "next_speaker": "beta",
        "done": False
    }


class ModeratorMeetingFlowTest(unittest.TestCase):
    @patch("main.generate_agent_response", new=fake_agent_response)
    def test_moderator_controls_agent_turns(self):
        with TestClient(main.app) as client:
            with client.websocket_connect("/ws/meeting") as websocket:
                websocket.send_json({
                    "type": "start",
                    "topic": "Moderator flow test"
                })
                self.assertEqual(
                    websocket.receive_json()["type"],
                    "meeting_started"
                )
                self.assertEqual(
                    websocket.receive_json()["type"],
                    "waiting_for_moderator"
                )

                websocket.send_json({
                    "type": "moderator_message",
                    "message": "Compare the options",
                    "target": "both"
                })
                events = [
                    websocket.receive_json()
                    for _ in range(6)
                ]
                self.assertEqual(
                    [event["type"] for event in events],
                    [
                        "moderator_message",
                        "agent_thinking",
                        "agent_message",
                        "agent_thinking",
                        "agent_message",
                        "waiting_for_moderator"
                    ]
                )
                self.assertEqual(events[0]["data"]["agent"], "moderator")
                self.assertEqual(events[2]["data"]["agent"], "alpha")
                self.assertEqual(events[4]["data"]["agent"], "beta")

                websocket.send_json({"type": "continue"})
                self.assertEqual(
                    websocket.receive_json()["data"]["agent"],
                    "alpha"
                )
                self.assertEqual(
                    websocket.receive_json()["data"]["agent"],
                    "alpha"
                )
                self.assertEqual(
                    websocket.receive_json()["type"],
                    "waiting_for_moderator"
                )

                websocket.send_json({"type": "stop"})
                completed = websocket.receive_json()
                self.assertEqual(completed["type"], "meeting_completed")
                self.assertEqual(completed["data"]["total_turns"], 4)


if __name__ == "__main__":
    unittest.main()
