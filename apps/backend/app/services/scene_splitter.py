"""Scene Splitter - mục 15 Bước 5. Mỗi 1-3 câu narration thành một scene."""
import re


def split_into_scenes(narration: str, max_sentences_per_scene: int = 2) -> list[str]:
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", narration) if s.strip()]
    scenes = []
    for i in range(0, len(sentences), max_sentences_per_scene):
        scenes.append(" ".join(sentences[i : i + max_sentences_per_scene]))
    return scenes or [narration]
