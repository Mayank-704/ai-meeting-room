import asyncio
import os

from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from agents import AGENTS, generate_agent_response

load_dotenv()

app = FastAPI(title="AI Meeting Room")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


@app.websocket("/ws/meeting")
async def meeting_socket(websocket: WebSocket):
    await websocket.accept()

    pause_event = asyncio.Event()
    pause_event.set()
    stop_event = asyncio.Event()
    send_lock = asyncio.Lock()
    history = []
    topic = ""
    meeting_started = False
    meeting_task = None

    async def send_event(event_type, data):
        async with send_lock:
            await websocket.send_json({
                "type": event_type,
                "data": data
            })

    async def generate_responses(agent_ids):
        try:
            for agent_id in agent_ids:
                await pause_event.wait()

                if stop_event.is_set():
                    break

                await send_event(
                    "agent_thinking",
                    {"agent": agent_id}
                )

                result = await generate_agent_response(
                    agent_id=agent_id,
                    topic=topic,
                    history=history
                )

                if stop_event.is_set():
                    break

                agent = AGENTS[agent_id]
                message = {
                    "agent": agent_id,
                    "name": agent["name"],
                    "message": result["message"],
                    "turn": len(history) + 1
                }
                history.append(message)

                await send_event("agent_message", message)

        except asyncio.CancelledError:
            raise

        except Exception as error:
            await send_event("error", {"message": str(error)})

        finally:
            if not stop_event.is_set() and pause_event.is_set():
                await send_event("waiting_for_moderator", {})

    try:
        while True:
            data = await websocket.receive_json()

            if not isinstance(data, dict):
                await send_event(
                    "error",
                    {"message": "Meeting actions must be JSON objects."}
                )
                continue

            action = data.get("type")
            if not isinstance(action, str):
                await send_event(
                    "error",
                    {"message": "Meeting action type must be a string."}
                )
                continue

            if action == "start":
                if meeting_started and not stop_event.is_set():
                    await send_event(
                        "error",
                        {"message": "A meeting is already active."}
                    )
                    continue

                requested_topic = data.get("topic", "")
                if not isinstance(requested_topic, str) or not requested_topic.strip():
                    await send_event(
                        "error",
                        {"message": "Enter a meeting topic before starting."}
                    )
                    continue

                if len(requested_topic) > 1000:
                    await send_event(
                        "error",
                        {"message": "Meeting topics must be 1000 characters or fewer."}
                    )
                    continue

                if meeting_task and not meeting_task.done():
                    meeting_task.cancel()
                    await asyncio.gather(meeting_task, return_exceptions=True)

                history = []
                topic = requested_topic.strip()
                meeting_started = True
                stop_event.clear()
                pause_event.set()

                await send_event(
                    "meeting_started",
                    {
                        "topic": topic,
                        "mode": "moderated"
                    }
                )
                await send_event("waiting_for_moderator", {})

            elif action == "pause":
                if meeting_started:
                    pause_event.clear()
                    await send_event("paused", {})

            elif action == "resume":
                if meeting_started:
                    pause_event.set()
                    await send_event("resumed", {})
                    if not meeting_task or meeting_task.done():
                        await send_event("waiting_for_moderator", {})

            elif action in {"moderator_message", "call_agent", "continue"}:
                if not meeting_started or stop_event.is_set():
                    await send_event(
                        "error",
                        {"message": "Start a meeting before calling an agent."}
                    )
                    continue

                if meeting_task and not meeting_task.done():
                    await send_event(
                        "error",
                        {"message": "Wait for the current agent response to finish."}
                    )
                    continue

                if action == "moderator_message":
                    message = data.get("message")
                    target = data.get("target")

                    if not isinstance(message, str) or not message.strip():
                        await send_event(
                            "error",
                            {"message": "Enter a message for the agents."}
                        )
                        continue

                    if len(message) > 2000:
                        await send_event(
                            "error",
                            {"message": "Moderator messages must be 2000 characters or fewer."}
                        )
                        continue

                    if target == "both":
                        agent_ids = list(AGENTS)
                    elif isinstance(target, str) and target in AGENTS:
                        agent_ids = [target]
                    else:
                        await send_event(
                            "error",
                            {"message": "Choose Alpha, Beta, or both agents."}
                        )
                        continue

                    moderator_message = {
                        "agent": "moderator",
                        "name": "Moderator",
                        "message": message.strip(),
                        "turn": len(history) + 1
                    }
                    history.append(moderator_message)
                    await send_event("moderator_message", moderator_message)

                elif action == "call_agent":
                    target = data.get("agent")
                    if not isinstance(target, str) or target not in AGENTS:
                        await send_event(
                            "error",
                            {"message": "Choose a valid agent to call."}
                        )
                        continue
                    agent_ids = [target]

                else:
                    previous_agent = next(
                        (
                            item["agent"]
                            for item in reversed(history)
                            if item.get("agent") in AGENTS
                        ),
                        None
                    )
                    next_agent = (
                        "beta" if previous_agent == "alpha" else "alpha"
                    )
                    agent_ids = [next_agent]

                meeting_task = asyncio.create_task(
                    generate_responses(agent_ids)
                )

            elif action == "stop":
                if meeting_started:
                    stop_event.set()
                    pause_event.set()

                    if meeting_task and not meeting_task.done():
                        meeting_task.cancel()
                        await asyncio.gather(
                            meeting_task,
                            return_exceptions=True
                        )

                    meeting_started = False
                    await send_event(
                        "meeting_completed",
                        {
                            "transcript": history,
                            "total_turns": len(history)
                        }
                    )

            else:
                await send_event(
                    "error",
                    {"message": "Unknown meeting action."}
                )

    except WebSocketDisconnect:
        stop_event.set()
        pause_event.set()

        if meeting_task and not meeting_task.done():
            meeting_task.cancel()
            await asyncio.gather(meeting_task, return_exceptions=True)


@app.get("/")
async def root():
    return {
        "status": "running",
        "application": "AI Meeting Room"
    }
