"""Gemini se ek sawaal poochne wala pehla script."""

import os
import sys

from dotenv import load_dotenv
from google import genai
from google.genai import types

DEFAULT_MODEL = "gemini-3.8-flash"  # GEMINI_MODEL na mile to yeh chalega
TIMEOUT_MS = 50_000  # har koshish ke liye 50 second
QUESTION = "Code review kya hota hai? Aasan Hinglish me 4-5 lines me samjhao."


def main():
    load_dotenv()  # .env ki values ko environment me daalta hai

    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not api_key:
        sys.exit("Error: API key nahi mili. .env me GEMINI_API_KEY=... likho.")

    model = os.getenv("GEMINI_MODEL") or DEFAULT_MODEL

    try:
        # Client key ko environment se khud utha leta hai.
        # attempts=5: pehli request + zyada se zyada 4 retry (503, 429 jaise server
        # errors par; timeout par nahi). Wait ~2 second se badhta hai, max 30.
        client = genai.Client(
            http_options=types.HttpOptions(
                timeout=TIMEOUT_MS,
                retry_options=types.HttpRetryOptions(
                    attempts=5, initial_delay=2, max_delay=30
                ),
            )
        )
        interaction = client.interactions.create(model=model, input=QUESTION)
        answer = interaction.output_text
    except Exception as error:
        # SDK alag-alag tarah ke errors deta hai, isliye sab yahin pakadte hain.
        # Error text me galti se key aa jaye to use chhupa dete hain.
        message = str(error).replace(api_key, "[key chhupayi gayi]")
        sys.exit(f"Error: Gemini request fail hui ({type(error).__name__}): {message}")

    if not answer:
        sys.exit("Error: Gemini ne khaali jawab diya.")

    print(answer)


if __name__ == "__main__":
    main()
