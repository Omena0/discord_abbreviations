"""Local OpenAI-compatible AI judge. No hosted API is required."""
from __future__ import annotations
import json
from typing import Mapping, Sequence
from openai import AsyncOpenAI
from .models import Evaluation, SpecialEffect

SYSTEM_PROMPT = """You judge creative reverse-acronym attacks in a casual Discord free-for-all.
Be permissive about grammar: slang, fragments, surreal humor and unconventional syntax are welcome.
Score each dimension from 0 to 1:
- grammar: sentence-like coherence and linguistic plausibility; this is especially important.
- relevance: how well the expansion connects to the recent conversation, including indirect associations.
- creativity: novelty, cleverness and surprising wordplay.
- fun: how funny/entertaining it is.
- rarity: uncommon vocabulary, not long/misspelled words. Usernames are common words.
Plausible invented words that sound real and fit the grammar are acceptable. Do not reward mere keyword repetition.
Detect zero or more independent effects; they can stack:
- brutal: a particularly harsh roast aimed at another player; 1.5x.
- self_glaze: author praises or hypes themselves; convert a portion of attack power to healing.
- reverse_crit: expansion reverse-abbreviates one complete previous message by another player,
  preserving all alphanumeric characters in order; 1.5x.
- partial_reverse_crit: covers a non-empty proper portion of one previous message in order; 1.1x.
Use only one previous message for reverse crit. Do not award brutal for a self-directed roast.
Return JSON only: grammar, relevance, creativity, fun, rarity, effects (array of effect names),
reverse_coverage, self_heal_fraction, summary. All scores/fractions are 0..1.
summary is one short user-facing explanation of the result, not internal reasoning or chain-of-thought.
"""


class AIJudge:
    def __init__(self, base_url: str, api_key: str, model: str,
                 timeout: float = 120.0, temperature: float = 0.0, max_tokens: int = 500) -> None:
        self.client = AsyncOpenAI(base_url=base_url, api_key=api_key, timeout=timeout)
        self.model, self.temperature, self.max_tokens = model, temperature, max_tokens

    async def evaluate(self, *, context: str, author: str, shorthand: str,
                       expansion: str, previous_messages: Sequence[Mapping[str, str]]) -> Evaluation:
        payload = {"author": author, "shorthand": shorthand, "expansion": expansion,
                   "recent_chat": context, "previous_messages": previous_messages}
        response = await self.client.chat.completions.create(
            model=self.model, temperature=self.temperature, max_tokens=self.max_tokens,
            response_format={"type": "json_object"},
            messages=[{"role": "system", "content": SYSTEM_PROMPT},
                      {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
        )
        data = json.loads(response.choices[0].message.content or "{}")
        required_scores = {"grammar", "relevance", "creativity", "fun", "rarity"}
        missing_scores = required_scores.difference(data)
        if missing_scores:
            raise ValueError(
                "AI judge response is missing required scores: "
                + ", ".join(sorted(missing_scores))
            )

        def score(key: str) -> float:
            return max(0.0, min(1.0, float(data.get(key, 0))))
        effects: list[SpecialEffect] = []
        raw_effects = data.get("effects", [])
        if isinstance(raw_effects, str):
            raw_effects = [raw_effects]
        for raw in raw_effects:
            try:
                parsed = SpecialEffect(raw)
            except ValueError:
                continue
            if parsed is not SpecialEffect.NONE and parsed not in effects:
                effects.append(parsed)
        if SpecialEffect.REVERSE_CRIT in effects:
            effects = [effect for effect in effects
                       if effect is not SpecialEffect.PARTIAL_REVERSE_CRIT]
        return Evaluation(
            grammar=score("grammar"), relevance=score("relevance"),
            creativity=score("creativity"), fun=score("fun"), rarity=score("rarity"),
            effects=effects, reverse_coverage=score("reverse_coverage"),
            self_heal_fraction=score("self_heal_fraction"),
            reasoning=str(data.get("summary", "")),
        )
