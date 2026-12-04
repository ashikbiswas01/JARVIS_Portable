from __future__ import annotations

import queue
import threading
from typing import Optional

from core.logger import get_logger


logger = get_logger("RealtimeAudio")


class RealtimeAudio:
    """
    Low-latency microphone and speaker manager.

    Input:
        Microphone -> PCM audio chunks -> input_queue

    Output:
        output_queue -> Speaker

    This class does not know anything about Groq.
    """

    def __init__(
        self,
        input_sample_rate: int = 16_000,
        output_sample_rate: int = 24_000,
        channels: int = 1,
        chunk_size: int = 320,
    ) -> None:

        self.input_sample_rate = input_sample_rate
        self.output_sample_rate = output_sample_rate
        self.channels = channels
        self.chunk_size = chunk_size

        self.input_queue: queue.Queue[bytes] = queue.Queue(
            maxsize=100
        )

        self.output_queue: queue.Queue[bytes] = queue.Queue(
            maxsize=100
        )

        self._running = False

        self._input_thread: Optional[
            threading.Thread
        ] = None

        self._output_thread: Optional[
            threading.Thread
        ] = None

        self._pyaudio = None

        self._input_stream = None
        self._output_stream = None

    # ==========================================================
    # START
    # ==========================================================

    def start(self) -> bool:

        if self._running:
            return True

        try:

            import pyaudio

            self._pyaudio = pyaudio.PyAudio()

            self._input_stream = self._pyaudio.open(
                format=pyaudio.paInt16,
                channels=self.channels,
                rate=self.input_sample_rate,
                input=True,
                frames_per_buffer=self.chunk_size,
            )

            self._output_stream = self._pyaudio.open(
                format=pyaudio.paInt16,
                channels=self.channels,
                rate=self.output_sample_rate,
                output=True,
                frames_per_buffer=self.chunk_size,
            )

            self._running = True

            self._input_thread = threading.Thread(
                target=self._capture_loop,
                name="JARVIS-Microphone",
                daemon=True,
            )

            self._output_thread = threading.Thread(
                target=self._playback_loop,
                name="JARVIS-Speaker",
                daemon=True,
            )

            self._input_thread.start()
            self._output_thread.start()

            logger.info(
                "Realtime audio system started."
            )

            return True

        except Exception as exc:

            logger.error(
                "Realtime audio startup failed: %s",
                exc,
            )

            self.stop()

            return False

    # ==========================================================
    # MICROPHONE
    # ==========================================================

    def _capture_loop(self) -> None:

        while self._running:

            try:

                if self._input_stream is None:
                    break

                audio = self._input_stream.read(
                    self.chunk_size,
                    exception_on_overflow=False,
                )

                if not audio:
                    continue

                try:

                    self.input_queue.put_nowait(
                        audio
                    )

                except queue.Full:

                    # Remove stale audio so latency
                    # doesn't continuously increase.

                    try:
                        self.input_queue.get_nowait()
                    except queue.Empty:
                        pass

                    try:
                        self.input_queue.put_nowait(
                            audio
                        )
                    except queue.Full:
                        pass

            except Exception as exc:

                if self._running:

                    logger.warning(
                        "Microphone error: %s",
                        exc,
                    )

    # ==========================================================
    # SPEAKER
    # ==========================================================

    def _playback_loop(self) -> None:

        while self._running:

            try:

                audio = self.output_queue.get(
                    timeout=0.1
                )

            except queue.Empty:
                continue

            try:

                if self._output_stream is not None:

                    self._output_stream.write(
                        audio
                    )

            except Exception as exc:

                if self._running:

                    logger.warning(
                        "Speaker error: %s",
                        exc,
                    )

    # ==========================================================
    # GET MICROPHONE DATA
    # ==========================================================

    def get_input(
        self,
        timeout: float = 0.1,
    ) -> bytes | None:

        try:

            return self.input_queue.get(
                timeout=timeout
            )

        except queue.Empty:

            return None

    # ==========================================================
    # PLAY AUDIO
    # ==========================================================

    def play_audio(
        self,
        audio_data: bytes,
    ) -> bool:

        if not audio_data:
            return False

        try:

            self.output_queue.put_nowait(
                audio_data
            )

            return True

        except queue.Full:

            logger.warning(
                "Speaker queue is full."
            )

            return False

    # ==========================================================
    # CLEAR INPUT
    # ==========================================================

    def clear_input(self) -> None:

        while True:

            try:
                self.input_queue.get_nowait()

            except queue.Empty:
                break

    # ==========================================================
    # CLEAR OUTPUT
    # ==========================================================

    def clear_output(self) -> None:

        while True:

            try:
                self.output_queue.get_nowait()

            except queue.Empty:
                break

    # ==========================================================
    # STOP
    # ==========================================================

    def stop(self) -> None:

        self._running = False

        try:

            if self._input_stream is not None:

                self._input_stream.stop_stream()
                self._input_stream.close()

        except Exception:
            pass

        try:

            if self._output_stream is not None:

                self._output_stream.stop_stream()
                self._output_stream.close()

        except Exception:
            pass

        self._input_stream = None
        self._output_stream = None

        try:

            if self._pyaudio is not None:
                self._pyaudio.terminate()

        except Exception:
            pass

        self._pyaudio = None

        self.clear_input()
        self.clear_output()

        logger.info(
            "Realtime audio system stopped."
        )

    # ==========================================================
    # STATUS
    # ==========================================================

    @property
    def running(self) -> bool:
        return self._running