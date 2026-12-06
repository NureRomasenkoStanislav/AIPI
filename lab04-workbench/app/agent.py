from __future__ import annotations

import os

from dotenv import load_dotenv
from google.adk.apps import App
from google.adk.models import Gemini
from google.genai import types

from app.workflow import build_workflow

load_dotenv()

MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

model = Gemini(
    model=MODEL_NAME,
    retry_options=types.HttpRetryOptions(attempts=3),
)

root_agent = build_workflow(model)

app = App(
    root_agent=root_agent,
    name="app",
)
