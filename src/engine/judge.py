"""Local OpenAI-compatible AI judge. No hosted API is required."""
from __future__ import annotations
import json
from openai import AsyncOpenAI
from .models import Evaluation, SpecialEffect

SYSTEM_PROMPT = """You judge creative reverse-acronym attacks in a casual Discord free-for-all.
Be permissive about grammar: slang, fragments, surreal humor and unconventional syntax are welcome.
Score each dimension from 0 to 1:
- grammar: sentence-like coherence and linguistic plausibility; weight this seriously.
- relevance: how well the expansion connects to the recent conversation, including indirect associations.
- creativity: novelty, cleverness and surprising wordplay.
- fun: how funny/entertaining it is.
Do not reward mere keyword repetition. Usernames are ordinary common words. Plausible invented words are acceptable.
Detect exactly one special effect:
- none
- brutal: a particularly harsh roast aimed at another player; normal brutal crit multiplier is 1.5.
- self_glaze: the author praises, compliments or hypes themselves; healing fraction is 0..1.
- reverse_crit: the expansion abbreviates one complete previous message by another player. All normalized alphanumeric characters in that one message must be covered in order.
- partial_reverse_crit: it covers only part of one previous message, in order; this gets 1.1x.
Do not classify ordinary jokes as brutal without a clear targeted roast. Self-glazing takes precedence over brutal if it is self-directed.
Return JSON only: grammar, relevance, creativity, fun, effect, reverse_coverage, self_heal_fraction, reasoning.
reasoning is a concise private rationale suitable for an ephemeral explanation, not user-facing damage text.
"""


class AIJudge:
    def __init__(self, base_url: str, api_key: str, model: str,
                 timeout: float = 120, temperature: float = 0, max_tokens: int = 500):
        self.client = AsyncOpenAI(base_url=base_url, api_key=api_key, timeout=timeout)
        self.model, self.temperature, self.max_tokens = model, temperature, max_tokens

    async def evaluate(self, *, context: str, author: str, shorthand: str,
                       expansion: str, previous_messages: list[dict]) -> Evaluation:
        payload = {"author": author, "shorthand": shorthand, "expansion": expansion,
                   "recent_chat": context, "previous_messages": previous_messages}
        response = await self.client.chat.completions.create(
            model=self.model,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            response_format={"type": "json_object"},
            messages=[{"role": "system", "content": SYSTEM_PROMPT},
                      {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
        )
        raw = response.choices[0].message.content or "{}"
        data = json.loads(raw)
        def score(key: str) -> float:
            return max(0.0, min(1.0, float(data.get(key, 0))))
        try:
            effect = SpecialEffect(data.get("effect", "none"))
        except ValueError:
            effect = SpecialEffect.NONE
        return Evaluation(score("grammar"), score("relevance"), score("creativity"),
                          score("fun"), effect,
                          max(0.0, min(1.0, float(data.get("reverse_coverage", 0)))),
                          max(0.0, min(1.0, float(data.get("self_heal_fraction", 0.5)))),
                          str(data.get("reasoning", "")))
