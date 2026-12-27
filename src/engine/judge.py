"""Local OpenAI-compatible AI judge. No hosted API is required."""
from __future__ import annotations
import json
from openai import AsyncOpenAI
from .models import Evaluation, SpecialEffect

SYSTEM_PROMPT = """You judge creative reverse-acronym attacks in a casual Discord free-for-all.
Be permissive about grammar: slang, fragments, surreal humor and unconventional syntax are welcome.
Score each dimension from 0 to 1:
- grammar: sentence-like coherence and linguistic plausibility; this is especially important.
- relevance: how well the expansion connects to the recent conversation, including indirect associations.
- creativity: novelty, cleverness and surprising wordplay.
- fun: how funny/entertaining it is.
- rarity: how uncommon the actual vocabulary is, not how long or misspelled the words are.
Usernames are valid common words. Plausible invented words that sound real and fit the grammar are acceptable.
Do not reward mere keyword repetition. Do not penalize intentional absurdity.
Detect one special effect:
- none
- brutal: a particularly harsh roast aimed at another player; 1.5x.
- self_glaze: author praises or hypes themselves; convert a portion of attack power to healing.
- reverse_crit: expansion reverse-abbreviates one complete previous message by another player, preserving all alphanumeric characters in order; 1.5x.
- partial_reverse_crit: it covers a non-empty proper portion of one previous message in order; 1.1x.
Use only one previous message for reverse crit. Prefer exact complete coverage over partial. Specials are not awarded merely for mentioning a previous message.
Return JSON only: grammar, relevance, creativity, fun, rarity, effect, reverse_coverage,
self_heal_fraction, reasoning. All scores and fractions are 0..1. reasoning is a concise private
rationale suitable for an ephemeral explanation, not user-facing damage text.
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
            model=self.model, temperature=self.temperature, max_tokens=self.max_tokens,
            response_format={"type": "json_object"},
            messages=[{"role": "system", "content": SYSTEM_PROMPT},
                      {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
        )
        data = json.loads(response.choices[0].message.content or "{}")
        def score(key: str) -> float:
            return max(0.0, min(1.0, float(data.get(key, 0))))
        try:
            effect = SpecialEffect(data.get("effect", "none"))
        except ValueError:
            effect = SpecialEffect.NONE
        return Evaluation(
            grammar=score("grammar"), relevance=score("relevance"),
            creativity=score("creativity"), fun=score("fun"), rarity=score("rarity"),
            effect=effect, reverse_coverage=score("reverse_coverage"),
            self_heal_fraction=score("self_heal_fraction"),
            reasoning=str(data.get("reasoning", "")),
        )
