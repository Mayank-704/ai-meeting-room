import asyncio
import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

import agents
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


class AgentModelTest(unittest.TestCase):
    def setUp(self):
        agents.CLIENTS.clear()

    def tearDown(self):
        agents.CLIENTS.clear()

    @patch.dict(os.environ, {
        "BASE_URL": "http://localhost:8000/v1",
        "AGENT_ALPHA_API_KEY": "alpha-key",
        "AGENT_BETA_API_KEY": "beta-key"
    })
    @patch("agents.AsyncOpenAI")
    def test_clients_use_each_agents_api_key(self, openai_client):
        agents.get_client("alpha")
        agents.get_client("beta")

        self.assertEqual(
            [call.kwargs["api_key"] for call in openai_client.call_args_list],
            ["alpha-key", "beta-key"]
        )
        self.assertTrue(all(
            call.kwargs["base_url"] == "http://localhost:8000/v1"
            for call in openai_client.call_args_list
        ))

    @patch.dict(os.environ, {
        "BASE_URL": "https://model.example/",
        "AGENT_ALPHA_API_KEY": "alpha-key"
    })
    @patch("agents.AsyncOpenAI")
    def test_clients_add_v1_for_a_root_endpoint(self, openai_client):
        agents.get_client("alpha")

        self.assertEqual(
            openai_client.call_args.kwargs["base_url"],
            "https://model.example/v1"
        )

    @patch("agents.get_client")
    def test_agent_requests_json_and_parses_the_response(self, get_client):
        completion = AsyncMock(return_value=SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(
                content='{"message":"A useful point.","next_speaker":"beta","done":false}'
            ))]
        ))
        get_client.return_value = SimpleNamespace(
            chat=SimpleNamespace(
                completions=SimpleNamespace(create=completion)
            )
        )

        result = asyncio.run(agents.generate_agent_response(
            "alpha",
            "Meeting topic",
            []
        ))

        self.assertEqual(result, {
            "message": "A useful point.",
            "next_speaker": "beta",
            "done": False
        })
        self.assertEqual(
            completion.await_args.kwargs["response_format"],
            {"type": "json_object"}
        )


if __name__ == "__main__":
    unittest.main()
