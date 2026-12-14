"""Pipecat voice pipeline over a WebSocket.

mode="voice": speech in, speech out  (Whisper STT -> Claude -> Piper TTS)
mode="text":  speech in, text out    (Whisper STT -> Claude), the bot's words stream to the UI
"""

import aiohttp
from fastapi import WebSocket
from loguru import logger

from pipecat.adapters.llm.schemas.function_schema import FunctionSchema
from pipecat.adapters.llm.schemas.tools_schema import ToolsSchema
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.frames.frames import LLMRunFrame
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineWorker, ProcessorUnusablePolicy
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import (
    LLMContextAggregatorPair,
    LLMUserAggregatorParams,
)
from pipecat.serializers.protobuf import ProtobufFrameSerializer
from pipecat.services.anthropic.llm import AnthropicLLMService
from pipecat.services.llm_service import FunctionCallParams
from pipecat.services.piper.tts import PiperHttpTTSService
from pipecat.services.whisper.stt import WhisperSTTService
from pipecat.transports.websocket.fastapi import FastAPIWebsocketParams, FastAPIWebsocketTransport
from pipecat.workers.runner import WorkerRunner

from . import config
from .prompts import system_prompt
from .tools import TOOLS, ToolContext


def _make_handler(tool, ctx: ToolContext):
    async def handler(params: FunctionCallParams):
        try:
            result = await tool.handler(ctx, dict(params.arguments or {}))
        except Exception as e:
            result = {"error": str(e)}
        logger.info(f"tool {tool.name} {params.arguments} -> {result}")
        await params.result_callback(result)

    return handler


async def run_voice_session(websocket: WebSocket, customer_id: str, mode: str = "voice"):
    speak = mode == "voice"
    ctx = ToolContext(customer_id=customer_id.upper())

    transport = FastAPIWebsocketTransport(
        websocket=websocket,
        params=FastAPIWebsocketParams(
            audio_in_enabled=True,
            audio_out_enabled=speak,
            add_wav_header=False,
            serializer=ProtobufFrameSerializer(),
        ),
    )

    stt = WhisperSTTService(
        device="cpu",
        compute_type="int8",
        settings=WhisperSTTService.Settings(model=config.WHISPER_MODEL),
    )

    llm = AnthropicLLMService(
        api_key=config.ANTHROPIC_API_KEY,
        settings=AnthropicLLMService.Settings(
            model=config.BOT_MODEL,
            system_instruction=system_prompt(ctx.customer_id),
            effort=config.BOT_EFFORT,
        ),
    )
    schemas = []
    for tool in TOOLS:
        schemas.append(FunctionSchema(tool.name, tool.description, tool.properties, tool.required))
        llm.register_function(tool.name, _make_handler(tool, ctx))

    context = LLMContext(tools=ToolsSchema(standard_tools=schemas))
    user_agg, assistant_agg = LLMContextAggregatorPair(
        context, user_params=LLMUserAggregatorParams(vad_analyzer=SileroVADAnalyzer())
    )

    async with aiohttp.ClientSession() as http:
        processors = [transport.input(), stt, user_agg, llm]
        if speak:
            processors.append(PiperHttpTTSService(base_url=f"{config.PIPER_URL}/synthesize", aiohttp_session=http))
        processors += [transport.output(), assistant_agg]

        worker = PipelineWorker(
            Pipeline(processors),
            idle_timeout_secs=300,
            processor_unusable_policy=ProcessorUnusablePolicy.END,
        )
        runner = WorkerRunner(handle_sigint=False)
        await runner.add_workers(worker)

        @transport.event_handler("on_client_connected")
        async def on_connected(_transport, _client):
            context.add_message({"role": "developer", "content": "Greet the customer briefly by first name if you know it."})
            await worker.queue_frames([LLMRunFrame()])

        @transport.event_handler("on_client_disconnected")
        async def on_disconnected(_transport, _client):
            await runner.cancel()

        await runner.run()
