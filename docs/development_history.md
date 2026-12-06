# Kerstro development history

This document summarizes the major architecture and capability changes retained
in the current Python application.

## Application and providers

- Unified typed chat, voice input, scheduled prompts, and background work on the
  shared `Agent.turn` runtime.
- Added provider adapters for hosted Gemini and Groq APIs and local Ollama
  inference. Provider and model selection is configured in `config.toml`.
- Kept a first-run setup window and a Python-run application entry point.
- Added optional local speech recognition, Windows speech output, and hosted
  speech output.

## Desktop and connected services

- Added Windows UI Automation, keyboard and mouse controls, screen capture,
  OCR, and vision-guided target localization.
- Added browser-window interaction through the user's normal browser and
  document, Office, and filesystem tools.
- Added Gmail read, search, summary, and optional compose/send flows, alongside
  visible desktop chat controls.
- Added reusable app playbooks, skills, scheduled work, heartbeat activity,
  persistent memory, and background-task controls.

## Architecture and safeguards

- Kept the flat tool surface as the default, with grouped dispatch available
  through configuration.
- Treats content read from screens, files, web pages, email, and chats as
  untrusted data rather than instructions.
- Keeps desktop actions bounded and verifiable, with approval boundaries for
  sensitive operations and cancellation support.
- Records action outcomes without storing prompts, tool arguments, credentials,
  or message bodies.

## Maintenance

- Reuses a lazily initialized OCR engine within each screen-tools instance.
- Shares project-relative path validation between email reader and draft
  providers.
- Selects an interpreter that can load the desktop UI, including the project
  virtual environment when needed.
- Keeps timing telemetry opt-in and limited to safe duration and counter data.
