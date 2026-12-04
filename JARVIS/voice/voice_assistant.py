from __future__ import annotations

from typing import Any, Optional, Tuple

import speech_recognition as sr

from core.logger import get_logger
from voice.voice_engine import VoiceEngine


class VoiceAssistant:
    """
    JARVIS Voice Assistant.

    WAKE WORD
    ---------
    English:
        Jarvis

    Bengali:
        জার্ভিস

    Optional natural variants:
        Hey Jarvis
        Hello Jarvis
        হ্যালো জার্ভিস

    LOCKED FLOW
    -----------
        Microphone
            ↓
        Speech Recognition
            ↓
        Jarvis Wake Word Detection
            ↓
        JARVIS READY / ACTIVE
            ↓
        Short listening acknowledgement (voice)

    READY FLOW
    ----------
        Microphone
            ↓
        Speech Recognition
            ↓
        Command recognized (any natural phrasing)
            ↓
        Acknowledge ("OK Boss.")  [local TTS, no AI]
            ↓
        JARVIS Core
            ↓
        Command Router / AI semantic understanding
            ↓
        Natural Response
            ↓
        VoiceEngine TTS

    ACTIVATION
    ----------
    - "Jarvis" is the wake word.
    - Random speech while locked is ignored.
    - Voice verification is not part of activation.
    """

    # ==========================================================
    # CONFIGURATION
    # ==========================================================

    # Maximum time to wait for speech to start.
    LISTEN_TIMEOUT = 4

    # Maximum length of one spoken command.
    PHRASE_TIME_LIMIT = 10

    # --------------------------------------------------------
    # ROOT-CAUSE FIX (see JARVIS_STT_FIX_NOTES.md):
    #
    # 0.15s was too short to produce a stable ambient-noise
    # sample. Since dynamic_energy_threshold is now disabled
    # (voice/voice_engine.py), this calibration is the ONLY
    # thing that sets the energy threshold for each listen()
    # call, so it needs to be long enough to be reliable.
    # A too-short/unstable sample was the main cause of
    # intermittent "No speech detected" / "Speech could not
    # be understood" results for the wake word.
    # --------------------------------------------------------
    AMBIENT_NOISE_DURATION = 0.8

    # ==========================================================
    # WAKE WORD
    # ==========================================================

    # Primary wake word:
    #
    #       Jarvis
    #       জার্ভিস
    #
    # Natural optional variants are also accepted.
    WAKE_WORDS = {
        "jarvis",
        "জার্ভিস",
        "জারভিস",

        # Natural variants
        "hey jarvis",
        "hello jarvis",
        "ok jarvis",
        "হ্যালো জার্ভিস",
        "হেই জার্ভিস",
        "হ্যালো jarvis",
        "hey জার্ভিস",
    }

    # Common speech-recognition forms / aliases.
    WAKE_ALIASES = (
        "jarvis",
        "জার্ভিস",
        "জারভিস",
    )

    # ==========================================================
    # INITIALIZATION
    # ==========================================================

    def __init__(
        self,
        jarvis: Any,
    ) -> None:

        self.logger = get_logger(
            "VoiceAssistant"
        )

        self.jarvis = jarvis

        # ------------------------------------------------------
        # Voice Engine
        # ------------------------------------------------------

        try:

            self.voice = VoiceEngine()

        except Exception as exc:

            self.logger.exception(
                "VoiceEngine initialization failed: "
                f"{exc}"
            )

            raise

        # ------------------------------------------------------
        # Runtime State
        # ------------------------------------------------------

        self.running = False

        # Exact AudioData captured from the microphone.
        self.last_audio: Optional[
            sr.AudioData
        ] = None

        self._welcome_spoken = False

        self.logger.info(
            "Voice assistant initialized."
        )

    # ==========================================================
    # START
    # ==========================================================

    def start(
        self,
        speak_welcome: bool = True,
    ) -> bool:
        """
        Start the voice assistant.
        """

        if self.running:

            self.logger.warning(
                "Voice assistant is already running."
            )

            return True

        if self.jarvis is None:

            self.logger.error(
                "JARVIS core is not available."
            )

            return False

        self.running = True

        self.logger.info(
            "Voice assistant started."
        )

        if (
            speak_welcome
            and not self._welcome_spoken
        ):

            self._speak_startup_welcome()

        return True

    # ==========================================================
    # STARTUP WELCOME
    # ==========================================================

    def _speak_startup_welcome(
        self,
    ) -> None:
        """
        Speak a short, consistent startup greeting.

        Startup is a locked state, so the greeting must not imply
        that JARVIS is already listening for commands.
        """

        import random

        messages = (
            "আশিক, JARVIS চালু হয়েছে। এখন তোমার ডাকের অপেক্ষায় আছি।",
            "JARVIS প্রস্তুত, আশিক। ডাকলেই সাড়া দেব।",
            "সিস্টেম প্রস্তুত। প্রয়োজন হলে জার্ভিস বলে ডাকো।",
            "আশিক, আমি প্রস্তুত। তোমার ডাকের অপেক্ষায় আছি।",
        )

        try:
            response = random.choice(messages)
            if self.speak_text(response):
                self._welcome_spoken = True
                self.logger.info("Startup welcome voice delivered.")
            else:
                self.logger.warning("Startup welcome voice could not be delivered.")

        except Exception as exc:
            self.logger.exception(
                "Startup welcome voice failed: %s",
                exc,
            )

    # ==========================================================
    # STOP
    # ==========================================================

    def stop(
        self,
    ) -> None:
        """
        Stop the voice assistant.
        """

        self.running = False

        self.last_audio = None

        try:

            self.voice.stop_speaking()

        except Exception:

            pass

        self.logger.info(
            "Voice assistant stopped."
        )

    # ==========================================================
    # NORMALIZE TEXT
    # ==========================================================

    @staticmethod
    def _normalize_text(
        text: str,
    ) -> str:
        """
        Normalize speech-recognition output.

        Removes punctuation and unnecessary whitespace while
        preserving English/Bengali text.
        """

        normalized = str(
            text or ""
        ).strip().lower()

        if not normalized:
            return ""

        # Remove zero-width characters.
        normalized = normalized.replace(
            "\u200c",
            "",
        )

        normalized = normalized.replace(
            "\u200d",
            "",
        )

        punctuation = (
            ",",
            ".",
            "!",
            "?",
            ":",
            ";",
            "।",
            "৷",
            "—",
            "-",
            "_",
            "\"",
            "'",
            "`",
            "“",
            "”",
            "‘",
            "’",
            "…",
        )

        for char in punctuation:

            normalized = normalized.replace(
                char,
                " ",
            )

        return " ".join(
            normalized.split()
        )

    # ----------------------------------------------------------
    # TRANSCRIPT QUALITY GATE (Phase 3)
    # ----------------------------------------------------------
    #
    # Distinguishes successful STT from actionable intent.
    # Rejects empty / ultra-short / pure-filler fragments before
    # they reach CommandRouter or the AI brain.
    # Does NOT require a verb; short valid commands still pass
    # (e.g. "লক", "stop", "pause", "3", "ওপেন ইউটিউব").
    #
    # This is NOT background-audio VAD. It only filters the
    # already-recognized text.

    # Minimum non-whitespace characters after normalization.
    MIN_COMMAND_CHARS = 2

    # Ultra-short single tokens that are still valid commands.
    # Keep this list tight; everything else under MIN_COMMAND_CHARS
    # is rejected.
    SHORT_ALLOWED_COMMANDS = frozenset({
        "লক",
        "lock",
        "stop",
        "pause",
        "play",
        "next",
        "prev",
        "back",
        "mute",
        "unmute",
        "yes",
        "no",
        "হ্যাঁ",
        "না",
        "ঠিক",
        "ok",
        "okay",
    })

    # Pure filler / incomplete fragments commonly produced by
    # partial STT or background speech. Reject only exact matches
    # after normalization so real commands are never blocked.
    REJECT_EXACT_FRAGMENTS = frozenset({
        "আমার",
        "নাম",
        "নাম্বার",
        "নাম্বর",
        "number",
        "name",
        "আমার নাম",
        "আমার নাম্বার",
        "আমার নাম্বর",
        "আমার নাম না",
        "আমার নাম না আমার নাম্বার",
        "আমার নাম না আমার নাম্বর",
        "my name",
        "my number",
    })

    def is_plausible_command(
        self,
        text: str,
    ) -> bool:
        """
        Return True if the transcript is worth routing.

        Rules (conservative):
        - empty / whitespace-only → reject
        - exact match in REJECT_EXACT_FRAGMENTS → reject
        - length < MIN_COMMAND_CHARS and not in SHORT_ALLOWED → reject
        - everything else → accept (including short valid commands
          and full Bengali/English sentences)

        Does not attempt intent classification. Does not change
        wake-word security (wake path never calls this).
        """
        normalized = self._normalize_text(text)
        if not normalized:
            return False

        if normalized in self.REJECT_EXACT_FRAGMENTS:
            return False

        # Allow pure digits (YouTube index, volume, etc.)
        if normalized.isdigit():
            return True

        if len(normalized) < self.MIN_COMMAND_CHARS:
            return normalized in self.SHORT_ALLOWED_COMMANDS

        # Single-token short allowlist still accepted at any length
        if normalized in self.SHORT_ALLOWED_COMMANDS:
            return True

        return True

    # ==========================================================
    # WAKE WORD NORMALIZATION
    # ==========================================================

    @classmethod
    def _normalize_wake_text(
        cls,
        text: str,
    ) -> str:
        """
        Normalize common wake-word recognition variants.
        """

        normalized = cls._normalize_text(
            text
        )

        if not normalized:
            return ""

        # Common STT variants of Hello.
        replacements = {
            "helo": "hello",
            "hellow": "hello",
            "hallo": "hello",
            "hullo": "hello",
            "halo": "hello",
            "হেলো": "হ্যালো",
            "হেল্লো": "হ্যালো",
            "হ্যাল": "হ্যালো",
            "হ্যালোো": "হ্যালো",
            "হ্যালো্": "হ্যালো",
        }

        for source, target in replacements.items():

            normalized = normalized.replace(
                source,
                target,
            )

        return " ".join(
            normalized.split()
        )

    # ==========================================================
    # LISTEN WITH AUDIO
    # ==========================================================

    def listen_with_audio(
        self,
    ) -> Tuple[
        Optional[str],
        Optional[sr.AudioData],
    ]:
        """
        Capture ONE microphone recording.

        Returns:
            (
                recognized_text,
                exact_audio_data,
            )

        The exact same AudioData is returned with the
        recognized text.
        """

        if not self.running:

            return (
                None,
                None,
            )

        audio: Optional[
            sr.AudioData
        ] = None

        try:

            recognizer = self.voice.recognizer

            # --------------------------------------------------
            # VoiceEngine TTS lock
            # --------------------------------------------------

            tts_lock = getattr(
                self.voice,
                "_tts_lock",
                None,
            )

            # --------------------------------------------------
            # Capture Function
            # --------------------------------------------------

            def _capture() -> Optional[
                sr.AudioData
            ]:

                nonlocal audio

                try:

                    with sr.Microphone() as source:

                        self.voice.listening = True

                        self.logger.info(
                            "Listening for voice input..."
                        )

                        # --------------------------------------------------
                        # Ambient Noise Calibration
                        # --------------------------------------------------

                        try:

                            recognizer.adjust_for_ambient_noise(
                                source,
                                duration=(
                                    self.AMBIENT_NOISE_DURATION
                                ),
                            )

                        except Exception as exc:

                            self.logger.debug(
                                "Ambient noise calibration "
                                f"skipped: {exc}"
                            )

                        # --------------------------------------------------
                        # ONE RECORDING
                        # --------------------------------------------------

                        try:

                            audio = recognizer.listen(
                                source,
                                timeout=(
                                    self.LISTEN_TIMEOUT
                                ),
                                phrase_time_limit=(
                                    self.PHRASE_TIME_LIMIT
                                ),
                            )

                        except sr.WaitTimeoutError:

                            self.logger.info(
                                "No speech detected."
                            )

                            return None

                        return audio

                finally:

                    self.voice.listening = False

            # --------------------------------------------------
            # Capture with TTS lock
            # --------------------------------------------------

            if tts_lock is not None:

                with tts_lock:

                    audio = _capture()

            else:

                audio = _capture()

            if audio is None:

                self.last_audio = None

                return (
                    None,
                    None,
                )

            # --------------------------------------------------
            # Store exact recording
            # --------------------------------------------------

            self.last_audio = audio

            try:
                raw_audio = audio.get_raw_data()
                sample_rate = getattr(audio, "sample_rate", 16000) or 16000
                sample_width = getattr(audio, "sample_width", 2) or 2
                duration_sec = len(raw_audio) / (sample_rate * sample_width)
                self.logger.info(
                    "Voice captured. Processing... | duration=%.2fs | energy_threshold=%s",
                    duration_sec,
                    getattr(recognizer, "energy_threshold", "unknown"),
                )
            except Exception:
                self.logger.info("Voice captured. Processing...")

            # --------------------------------------------------
            # Speech Recognition (CENTRAL PATH)
            # --------------------------------------------------
            # IMPORTANT:
            # Do NOT call recognize_google() directly here.
            # All recognition must go through
            # VoiceEngine.recognize_audio() so that:
            #   - bn-BD + en-US fallback is applied
            #   - diagnostic logging is consistent
            #   - there is only one recognition implementation
            # --------------------------------------------------

            try:
                text = self.voice.recognize_audio(audio)
            except Exception as exc:
                self.logger.exception(
                    "Central STT failed: %s",
                    exc,
                )
                return (None, audio)

            text = str(text or "").strip()

            if not text:
                self.logger.info(
                    "Speech could not be understood "
                    "(after multi-language fallback)."
                )
                return (None, audio)

            self.logger.info(
                "Recognized speech (final): %s",
                text,
            )

            return (text, audio)

        except Exception as exc:

            self.logger.exception(
                "Voice input failed: "
                f"{exc}"
            )

            return (
                None,
                None,
            )

        finally:

            self.voice.listening = False

    # ==========================================================
    # NORMAL LISTEN
    # ==========================================================

    def listen(
        self,
    ) -> Optional[str]:
        """
        Normal voice input.
        """

        text, _ = self.listen_with_audio()

        return text

    # ==========================================================
    # WAKE WORD DETECTION
    # ==========================================================

    def is_wake_word(
        self,
        text: str,
    ) -> bool:
        """
        Detect JARVIS as the dedicated wake word.

        Accepted:
            Jarvis
            জার্ভিস
            Hey Jarvis
            Hello Jarvis
            হ্যালো জার্ভিস

        Saying only "Jarvis" activates READY and triggers
        an immediate voice reply.
        """

        normalized = self._normalize_text(
            text
        )

        if not normalized:

            return False

        wake_normalized = (
            self._normalize_wake_text(
                normalized
            )
        )

        # ------------------------------------------------------
        # Exact wake words
        # ------------------------------------------------------

        for wake_word in self.WAKE_WORDS:

            candidate = (
                self._normalize_wake_text(
                    wake_word
                )
            )

            if wake_normalized == candidate:

                self.logger.info(
                    "Wake word detected: "
                    f"{normalized}"
                )

                return True

        # ------------------------------------------------------
        # Wake-word aliases
        # ------------------------------------------------------

        for alias in self.WAKE_ALIASES:

            alias_normalized = (
                self._normalize_wake_text(
                    alias
                )
            )

            # Exact single-word match.
            if wake_normalized == alias_normalized:

                self.logger.info(
                    "Wake word detected: "
                    f"{normalized}"
                )

                return True

        return False

    # ==========================================================
    # AI VOICE RESPONSE
    # ==========================================================

    def _generate_voice_response(
        self,
        event: str,
        context: str = "",
    ) -> str:
        """
        Generate natural JARVIS voice response.

        AI is responsible ONLY for language generation.

        AI does NOT decide:
            - authentication
            - unlocking
            - permissions
            - security
            - command execution
        """

        if self.jarvis is None:

            return ""

        try:

            prompt = f"""
You are the voice personality of JARVIS.

Event:
{event}

Context:
{context}

Generate one short, natural spoken response.

Rules:
- Be friendly and natural.
- Match the user's language where possible.
- Bengali input/context -> natural Bengali.
- English input/context -> natural English.
- Banglish may be used naturally.
- Do not sound robotic.
- Do not mention internal implementation.
- Do not mention Python, APIs, routers, controllers,
  security modules, JSON, backend details, or code.
- Do not repeat the wake word unnecessarily.
- Do not claim authentication unless the supplied
  context explicitly confirms successful authentication.
- Do not claim an action was completed unless the
  supplied event/context confirms it.
- Keep the response concise because it will be spoken aloud.
- Return ONLY the sentence JARVIS should say.
"""

            # --------------------------------------------------
            # Preferred JARVIS Core API
            # --------------------------------------------------

            if hasattr(
                self.jarvis,
                "generate_ai_response",
            ):

                response = (
                    self.jarvis.generate_ai_response(
                        prompt
                    )
                )

            # --------------------------------------------------
            # Compatibility API
            # --------------------------------------------------

            elif hasattr(
                self.jarvis,
                "ask_ai",
            ):

                response = (
                    self.jarvis.ask_ai(
                        prompt
                    )
                )

            else:

                self.logger.warning(
                    "No AI response method available "
                    "on JARVIS core."
                )

                return ""

            if response:

                return str(
                    response
                ).strip()

        except Exception as exc:

            self.logger.warning(
                "AI voice response generation failed: "
                f"{exc}"
            )

        return ""

    # ==========================================================
    # PUBLIC AI RESPONSE
    # ==========================================================

    def generate_voice_response(
        self,
        event: str,
        context: str = "",
    ) -> str:
        """
        Public interface for natural voice responses.
        """

        return self._generate_voice_response(
            event=event,
            context=context,
        )

    # ==========================================================
    # AUTHENTICATE SAME AUDIO
    # ==========================================================

    def authenticate_audio(
        self,
        audio: Optional[sr.AudioData],
    ) -> bool:
        """
        Voice verification is disabled in the wake-up flow.

        Activation uses the Hello wake word only.
        This method is kept for compatibility and always
        returns False so leftover callers cannot treat a
        speaker match as authentication.
        """

        self.logger.info(
            "Voice verification is disabled. "
            "Wake-word activation does not verify the speaker."
        )

        return False

    # ==========================================================
    # AUDIO COMPATIBILITY
    # ==========================================================

    def _verify_audio_compat(
        self,
        audio: sr.AudioData,
    ) -> bool:
        """
        Compatibility helper kept unused.

        Voice verification is no longer part of activation.
        """

        self.logger.info(
            "Voice verification compatibility path is disabled."
        )

        return False

    # ==========================================================
    # COMPATIBILITY AUTHENTICATE
    # ==========================================================

    def authenticate(
        self,
    ) -> bool:
        """
        Compatibility authentication method.

        Voice verification is disabled. Activation must go
        through Jarvis wake-word detection instead.
        """

        self.logger.info(
            "Voice verification is disabled. "
            "Use the Jarvis wake word to activate JARVIS."
        )

        return False

    # ==========================================================
    # AUTHENTICATION STATE
    # ==========================================================

    def _set_jarvis_authenticated(
        self,
        authenticated: bool,
    ) -> None:
        """
        Synchronize authentication state with JARVIS Core.
        """

        if self.jarvis is None:

            return

        # ------------------------------------------------------
        # Preferred Core API
        # ------------------------------------------------------

        try:

            if hasattr(
                self.jarvis,
                "set_authenticated",
            ):

                self.jarvis.set_authenticated(
                    bool(
                        authenticated
                    )
                )

                return

        except Exception as exc:

            self.logger.warning(
                "set_authenticated() failed: "
                f"{exc}"
            )

        # ------------------------------------------------------
        # Compatibility fallback
        # ------------------------------------------------------

        try:

            self.jarvis.authenticated = bool(
                authenticated
            )

        except Exception:

            pass

        try:

            from core.state import JarvisState

            if authenticated:

                self.jarvis.state = (
                    JarvisState.READY
                )

            else:

                self.jarvis.state = (
                    JarvisState.LOCKED
                )

        except Exception as exc:

            self.logger.warning(
                "Unable to synchronize JARVIS state: "
                f"{exc}"
            )

    # ==========================================================
    # WAKE-WORD ACTIVATION
    # ==========================================================

    def _activate_from_wake_word(
        self,
    ) -> bool:
        """
        Unlock JARVIS immediately after "Jarvis" is detected.

        Voice verification is not used.
        """

        if self.jarvis is None:

            self.logger.error(
                "JARVIS core is not available."
            )

            return False

        try:

            if hasattr(
                self.jarvis,
                "unlock",
            ):

                activated = bool(
                    self.jarvis.unlock(
                        verified=True
                    )
                )

            else:

                self._set_jarvis_authenticated(
                    True
                )

                activated = True

        except Exception as exc:

            self.logger.exception(
                "Wake-word activation failed: "
                f"{exc}"
            )

            return False

        if not activated:

            self.logger.warning(
                "Jarvis wake word detected, "
                "but JARVIS could not enter READY."
            )

            return False

        self.logger.info(
            "Jarvis wake word detected. "
            "JARVIS is now ACTIVE."
        )

        self.acknowledge_listening()

        # Keep alternate VoiceAssistant activation paths in sync with main.py:
        # dashboard opens only after the core confirms a successful unlock.
        try:
            dashboard_controller = getattr(
                self.jarvis,
                "dashboard_controller",
                None,
            )
            if dashboard_controller is not None:
                result = dashboard_controller.open_dashboard()
                if not result.get("success"):
                    self.logger.warning(
                        "Dashboard auto-open failed: %s",
                        result.get("error", "unknown error"),
                    )
        except Exception as dashboard_error:
            self.logger.warning(
                "Dashboard auto-open failed: %s",
                dashboard_error,
            )

        return True

    # ==========================================================
    # SPEAK TEXT
    # ==========================================================

    def speak_text(
        self,
        text: str,
    ) -> bool:
        """
        Speak text using VoiceEngine.
        """

        if not text:

            return False

        text = str(
            text
        ).strip()

        if not text:

            return False

        try:

            result = self.voice.speak(
                text
            )

            # Some VoiceEngine versions return None
            # after successful speech.
            if result is None:

                return True

            ok = bool(result)
            if not ok:
                self.logger.warning(
                    "TTS returned False (no audio). "
                    "Check edge-tts / pygame / speakers."
                )
                print(
                    "[JARVIS TTS] Speech failed — "
                    "check console above for details. "
                    "Try: pip install edge-tts pygame pyttsx3"
                )
            return ok

        except Exception as exc:

            self.logger.exception(
                "Voice output failed: "
                f"{exc}"
            )
            print(f"[JARVIS TTS] Voice output failed: {exc}")
            return False

    # ==========================================================
    # COMMAND ACKNOWLEDGEMENT
    # ==========================================================

    def acknowledge_command(
        self,
    ) -> None:
        """
        Immediately acknowledge a successfully recognized
        command with a local, deterministic phrase.

        Spoken before command routing / execution.
        Does not use any AI / LLM.
        Failure here must never block command processing.
        """

        try:

            self.logger.info(
                "Acknowledging command: OK Boss."
            )

            self.speak_text(
                "OK Boss."
            )

        except Exception as exc:

            self.logger.warning(
                "Command acknowledgement TTS failed: "
                f"{exc}"
            )

    def acknowledge_listening(
        self,
        extra_message: str = "",
    ) -> None:
        """
        Give a brief, natural acknowledgement after wake-word
        activation. Uses curated local phrases, not AI-generated
        personality messages.
        """

        import random

        messages = (
            "হ্যাঁ, বলো। শুনছি।",
            "শুনছি, বলো।",
            "হ্যাঁ, কী দরকার?",
            "বলো, আমি শুনছি।",
            "হ্যাঁ আশিক, বলো।",
        )

        try:
            base = random.choice(messages)

            self.logger.info(
                "Acknowledging wake word: %s",
                base,
            )

            text = base
            if extra_message and str(extra_message).strip():
                text = f"{base} {str(extra_message).strip()}"

            self.speak_text(text)

        except Exception as exc:
            self.logger.warning(
                "Listening acknowledgement TTS failed: %s",
                exc,
            )

    # ==========================================================
    # PROCESS VOICE COMMAND
    # ==========================================================

    def process_voice_command(
        self,
        command: str,
    ) -> Any:
        """
        Send voice command through JARVIS Core.
        """

        if not command:

            return None

        if self.jarvis is None:

            return None

        try:

            return self.jarvis.process_command(
                command
            )

        except Exception as exc:

            self.logger.exception(
                "Voice command processing failed: "
                f"{exc}"
            )

            return None

    # ==========================================================
    # RESPONSE TEXT
    # ==========================================================

    def _get_response_text(
        self,
        result: Any,
    ) -> str:
        """
        Extract final user-facing response.
        """

        if result is None:

            return ""

        if isinstance(
            result,
            str,
        ):

            return result.strip()

        if isinstance(
            result,
            dict,
        ):

            message = result.get(
                "message"
            )

            if message is not None:

                return str(
                    message
                ).strip()

            response = result.get(
                "response"
            )

            if response is not None:

                return str(
                    response
                ).strip()

            return ""

        return str(
            result
        ).strip()

    # ==========================================================
    # SPEAK RESPONSE
    # ==========================================================

    def speak_response(
        self,
        result: Any,
    ) -> None:
        """
        Speak final JARVIS response.
        """

        text = self._get_response_text(
            result
        )

        if not text:

            return

        self.speak_text(
            text
        )

    # ==========================================================
    # RUN ONCE
    # ==========================================================

    def run_once(
        self,
    ) -> Optional[Any]:
        """
        One voice cycle.

        LOCKED:
            Listen
            ↓
            Detect HELLO
            ↓
            Unlock / ACTIVE
            ↓
            Acknowledge listening

        READY:
            Listen
            ↓
            Command recognized
            ↓
            Acknowledge ("OK Boss.")
            ↓
            Process command
            ↓
            Speak response
        """

        text, _ = (
            self.listen_with_audio()
        )

        if not text:

            return None

        # ------------------------------------------------------
        # Current authentication state
        # ------------------------------------------------------

        try:

            authenticated = bool(
                getattr(
                    self.jarvis,
                    "authenticated",
                    False,
                )
            )

        except Exception:

            authenticated = False

        # ======================================================
        # LOCKED MODE
        # ======================================================

        if not authenticated:

            if not self.is_wake_word(
                text
            ):

                self.logger.info(
                    "Ignoring speech while JARVIS is locked."
                )

                return None

            activated = (
                self._activate_from_wake_word()
            )

            if activated:

                return {
                    "authenticated": True,
                    "action": "wake_word_activated",
                }

            return {
                "authenticated": False,
                "action": "wake_word_activation_failed",
            }

        # ======================================================
        # READY MODE
        # ======================================================

        # Transcript quality gate (Phase 3): successful STT is not
        # the same as actionable intent. Reject pure filler /
        # ultra-short fragments before ack + routing + AI.
        if not self.is_plausible_command(text):
            self.logger.info(
                "Transcript rejected (not a plausible command): %r",
                text,
            )
            return {
                "action": "transcript_rejected",
                "text": text,
            }

        # Instant local acknowledgement — before routing /
        # execution. Does not use AI and does not imply the
        # command has finished.
        self.acknowledge_command()

        result = (
            self.process_voice_command(
                text
            )
        )

        self.speak_response(
            result
        )

        return result

    # ==========================================================
    # CONTINUOUS MODE
    # ==========================================================

    def run(
        self,
    ) -> None:
        """
        Continuous voice mode.

        LOCKED:
            Hello
              ↓
            READY / ACTIVE
              ↓
            Listening acknowledgement

        READY:
            Voice command
              ↓
            JARVIS Core
              ↓
            Response
              ↓
            TTS
        """

        if not self.start(
            speak_welcome=True
        ):

            return

        self.logger.info(
            "Continuous voice mode started."
        )

        try:

            while self.running:

                # ------------------------------------------------
                # Current authentication state
                # ------------------------------------------------

                try:

                    authenticated = bool(
                        getattr(
                            self.jarvis,
                            "authenticated",
                            False,
                        )
                    )

                except Exception:

                    authenticated = False

                # =================================================
                # LOCKED MODE
                # =================================================

                if not authenticated:

                    text, _ = (
                        self.listen_with_audio()
                    )

                    if not text:

                        continue

                    # ------------------------------------------------
                    # HELLO WAKE WORD
                    # ------------------------------------------------

                    if not self.is_wake_word(
                        text
                    ):

                        self.logger.debug(
                            "Ignoring speech while "
                            "JARVIS is locked."
                        )

                        continue

                    self._activate_from_wake_word()

                    continue

                # =================================================
                # READY MODE
                # =================================================

                command = self.listen()

                if not command:

                    continue

                # Transcript quality gate (Phase 3)
                if not self.is_plausible_command(command):
                    self.logger.info(
                        "Transcript rejected (not a plausible command): %r",
                        command,
                    )
                    continue

                # ------------------------------------------------
                # Instant local acknowledgement — before routing /
                # execution. Does not use AI and does not imply the
                # command has finished.
                # ------------------------------------------------

                self.acknowledge_command()

                # ------------------------------------------------
                # Process command
                # ------------------------------------------------

                result = (
                    self.process_voice_command(
                        command
                    )
                )

                # ------------------------------------------------
                # Speak response
                # ------------------------------------------------

                self.speak_response(
                    result
                )

        except KeyboardInterrupt:

            self.logger.info(
                "Voice assistant interrupted."
            )

        except Exception as exc:

            self.logger.exception(
                "Voice assistant loop failed: "
                f"{exc}"
            )

        finally:

            self.stop()