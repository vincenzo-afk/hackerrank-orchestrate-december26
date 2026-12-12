"""Creative recommendations grounded in vision descriptions and results, plus new-creative briefs.

Code decides every recommendation (which ad, which element, keep or edit, which source).
The vision model only describes media; the text model only words a brief, and a brief is
rejected (deterministic template used instead) if it cites an id outside the case's evidence
or states a number that is not in the evidence.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Sequence

from .compare import SegmentIdea, segment_idea_text
from .narrate import numbers_in
from .retrieve import Evidence, visible_segments
from .vision import VisionClient, mmss, usable

BRIEF_KEYS = ("scene_type", "scene", "headline", "copy", "cta", "evidence_ids")


@dataclass
class FrameView:
    """Vision description of one sampled video frame."""

    segment_id: str
    delivery_id: str
    at_ms: int
    start_ms: int
    end_ms: int
    result: dict[str, Any]

    @property
    def window(self) -> str:
        return f"{mmss(self.start_ms)}-{mmss(self.end_ms)}"


@dataclass
class MediaView:
    """Vision descriptions for one ad's media."""

    ad_id: str
    kind: str  # "image" or "video"
    image: dict[str, Any] | None = None
    frames: list[FrameView] = field(default_factory=list)
    card: str = ""  # "card k of n" for a carousel image ad


def gather(ev: Evidence, vision: VisionClient, ad_ids: Sequence[str]) -> dict[str, MediaView]:
    """Describe the media of the given ads: whole images; video frames at each visible segment's start and midpoint."""
    views: dict[str, MediaView] = {}
    for ad_id in dict.fromkeys(ad_ids):
        ad = ev.store.ads.get(ad_id)
        if ad is None or not ad.media:
            continue
        files = [f.strip() for f in ad.media.split(str(vision.settings["media_separator"])) if f.strip()]
        if not vision.is_video(files[0]):
            results = [vision.inspect_image(vision.path_for(f)) for f in files]
            pick = next((i for i, r in enumerate(results) if r.get("status") != "unavailable"), 0)
            views[ad_id] = MediaView(ad_id, "image", image=results[pick],
                                     card=f"card {pick + 1} of {len(files)}" if len(files) > 1 else "")
            continue
        path = vision.path_for(files[0])
        view = MediaView(ad_id, "video")
        for ds in ev.deliveries.values():
            for d in ds:
                if d.ad != ad_id:
                    continue
                for s in visible_segments(ev.store, d.id, ev.request.cutoff):
                    for at in dict.fromkeys((s.start_ms, (s.start_ms + s.end_ms) // 2)):
                        view.frames.append(FrameView(s.id, d.id, at, s.start_ms, s.end_ms,
                                                     vision.inspect_frame(path, at)))
        if view.frames:
            views[ad_id] = view
    return views


def describe(r: dict[str, Any]) -> str:
    """Short factual phrase from a vision description (only fields the model reported)."""
    parts = []
    if r.get("product"):
        parts.append(f"product: {r['product']}")
    if r.get("person"):
        parts.append(f"person: {r['person']}")
    if r.get("headline_text"):
        parts.append(f"headline text '{r['headline_text']}'")
    if r.get("offer"):
        parts.append(f"offer '{r['offer']}'")
    parts.append(f"CTA '{r['cta']}'" if r.get("cta") else "no CTA visible")
    return "; ".join(parts)


def _frame_ref(f: FrameView, model: str) -> dict[str, str]:
    return {"source_id": f.segment_id,
            "detail": f"Video frame of {f.delivery_id} at {mmss(f.at_ms)} (window {f.window}, from the start of the "
                      f"original video; vision {model}, confidence {f.result.get('confidence')}): {describe(f.result)}"}


def _image_ref(ad_id: str, r: dict[str, Any], model: str, card: str = "") -> dict[str, str]:
    what = f"Image {card} of {ad_id}" if card else f"Image of {ad_id}"
    return {"source_id": ad_id,
            "detail": f"{what} (vision {model}, confidence {r.get('confidence')}): {describe(r)}"}


def recommend(ev: Evidence, funded: Sequence[tuple[Any, float]], fallback_cands: Sequence[Any],
              idea: SegmentIdea | None, views: dict[str, MediaView], ok_conf: list[str], model: str,
              fmt_result: Any) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Keep / edit recommendations, each naming the element, the reason and its source id."""
    creatives: list[dict[str, Any]] = []
    refs: list[dict[str, str]] = []
    if idea is not None:
        view = views.get(idea.ad_id)
        frames = [f for f in (view.frames if view else []) if usable(f.result, ok_conf)]
        top = next((f for f in frames if f.segment_id == idea.segment_id and f.delivery_id == idea.delivery_id), None)
        opening = next((f for f in frames if f.segment_id == idea.opening_id and f.delivery_id == idea.delivery_id), None)
        what = f" ({describe(top.result)})" if top else ""
        was = f" ({describe(opening.result)})" if opening else ""
        creatives.append({
            "ad_variant_id": idea.ad_id, "action": "edit", "element": "video opening", "reference": idea.reference,
            "proposed_change": f"Open with the {idea.reference} scene{what} instead of the opening "
                               f"{idea.opening_reference}{was}: {segment_idea_text(idea)}.",
            "reason": ("Later-segment outcomes per start beat the opening." if idea.basis == "outcomes" else
                       "Click hint only; judge the cut on qualifying outcomes and the secondary limit, not clicks."),
            "source_id": idea.segment_id})
        refs.append({"source_id": idea.segment_id, "detail": f"{idea.delivery_id} segment {idea.reference}: "
                     f"{idea.best_count} {'outcomes' if idea.basis == 'outcomes' else 'CTA clicks (hint)'} on "
                     f"{idea.best_starts} starts"})
        refs.append({"source_id": idea.opening_id, "detail": f"{idea.delivery_id} opening {idea.opening_reference}: "
                     f"{idea.opening_count} {'outcomes' if idea.basis == 'outcomes' else 'CTA clicks (hint)'} on "
                     f"{idea.opening_starts} starts"})
        refs.extend(_frame_ref(f, model) for f in (top, opening) if f is not None)
        return creatives, refs
    targets = [(c, a) for c, a in funded][:2] or [(c, None) for c in fallback_cands][:1]
    for c, amount in targets:
        view = views.get(c.ad.id)
        result_txt = fmt_result(c)
        status = "funded" if amount is not None else "best-ranked candidate (not funded)"
        r = view.image if view and view.kind == "image" else None
        if view and view.kind == "video":
            r = next((f.result for f in view.frames if usable(f.result, ok_conf)), None)
            fr = next((f for f in view.frames if usable(f.result, ok_conf)), None)
        if r is not None and usable(r, ok_conf):
            ref = _frame_ref(fr, model) if view and view.kind == "video" else _image_ref(c.ad.id, r, model, view.card)
            refs.append(ref)
            sid = ref["source_id"]
            where = (f"{fr.delivery_id} {mmss(fr.at_ms)} (window {fr.window})" if view and view.kind == "video"
                     else (f"image ({view.card})" if view and view.card else "image"))
            if r.get("headline_text"):
                creatives.append({
                    "ad_variant_id": c.ad.id, "action": "keep", "element": "headline text", "reference": r["headline_text"],
                    "proposed_change": f"Keep the headline text '{r['headline_text']}' shown in the {where}; it is on "
                                       f"the {status} ad ({result_txt}).", "source_id": sid})
            if not r.get("cta") and c.ad.cta:
                creatives.append({
                    "ad_variant_id": c.ad.id, "action": "edit", "element": "visible CTA", "reference": where,
                    "proposed_change": f"Add the button label '{c.ad.cta}' as visible text; the {where} shows no "
                                       f"call to action.", "source_id": sid})
            elif r.get("cta"):
                creatives.append({
                    "ad_variant_id": c.ad.id, "action": "keep", "element": "visible CTA", "reference": r["cta"],
                    "proposed_change": f"Keep the visible call to action '{r['cta']}' in the {where}.", "source_id": sid})
            continue
        line = re.split(r"(?<=[.!?])\s", (c.ad.copy or "").strip())[0][:160]
        if line:
            creatives.append({"ad_variant_id": c.ad.id, "action": "keep", "element": "ad copy", "reference": line,
                              "proposed_change": f"Keep the opening line \"{line}\" on the {status} ad ({result_txt}); "
                                                 f"no usable media description is available, so no visual change is "
                                                 f"proposed.", "source_id": c.ad.id})
            refs.append({"source_id": c.ad.id, "detail": f"Ad copy and CTA for {c.ad.id}"})
    return creatives, refs


# ------------------------------------------------------------------ briefs
def brief_scene_type(question: str, patterns: dict[str, Any], base_kind: str | None) -> str:
    """'image' or 'video' from the configured scene words in the request, else the base ad's media kind."""
    if any(re.search(p, question or "") for p in patterns.get("brief_image_words", [])):
        return "image"
    if any(re.search(p, question or "") for p in patterns.get("brief_video_words", [])):
        return "video"
    return base_kind or "image"


def validate_brief(obj: Any, evidence_ids: set[str], evidence_text: str, scene_type: str) -> list[str]:
    """Reasons to reject a model brief (empty list = accepted)."""
    if not isinstance(obj, dict) or set(obj) != set(BRIEF_KEYS):
        return [f"keys must be exactly {list(BRIEF_KEYS)}"]
    errs = []
    for k in ("scene", "headline", "copy", "cta"):
        if not isinstance(obj[k], str) or not obj[k].strip():
            errs.append(f"{k} must be non-empty text")
    if obj["scene_type"] != scene_type:
        errs.append(f"scene_type must be {scene_type!r}")
    ids = obj["evidence_ids"]
    if not isinstance(ids, list) or not ids or not all(isinstance(i, str) for i in ids):
        errs.append("evidence_ids must be a non-empty list of ids")
    else:
        bad = [i for i in ids if i not in evidence_ids]
        if bad:
            errs.append(f"evidence_ids not in the case evidence: {bad}")
    if not errs:
        text = " ".join(str(obj[k]) for k in ("scene", "headline", "copy", "cta"))
        extra = numbers_in(text) - numbers_in(evidence_text)
        if extra:
            errs.append(f"numbers not in the evidence: {sorted(extra)}")
    return errs


def template_brief(scene_type: str, base: Any | None, view: MediaView | None, ok_conf: list[str],
                   evidence_ids: list[str]) -> dict[str, Any]:
    """Deterministic brief built only from the base ad's copy, CTA and its media description."""
    r = None
    if view is not None:
        r = view.image if view.kind == "image" else next((f.result for f in view.frames if usable(f.result, ok_conf)), None)
    r = r if r is not None and usable(r, ok_conf) else {}
    shown = r.get("product") or "the product"
    setting = f" in {r['background']}" if r.get("background") else ""
    line = re.split(r"(?<=[.!?])\s", ((base.ad.copy if base else "") or "").strip())[0][:120]
    return {"scene_type": scene_type,
            "scene": f"{'A still image' if scene_type == 'image' else 'A short video'} showing {shown}{setting}.",
            "headline": r.get("headline_text") or line or "",
            "copy": line,
            "cta": (base.ad.cta if base and base.ad.cta else r.get("cta")) or "",
            "evidence_ids": evidence_ids}


def make_brief(question: str, patterns: dict[str, Any], base: Any | None, views: dict[str, MediaView],
               ok_conf: list[str], refs: list[dict[str, str]], writer: Any | None,
               brief_cfg: dict[str, Any]) -> tuple[dict[str, Any], str]:
    """Return (brief, source) where source is 'model' or 'template' (with rejection reasons in the trace)."""
    view = views.get(base.ad.id) if base else None
    scene_type = brief_scene_type(question, patterns, view.kind if view else None)
    evidence_ids = list(dict.fromkeys(r["source_id"] for r in refs))
    evidence_text = "\n".join(f"{r['source_id']}: {r['detail']}" for r in refs)
    base_ids = [i for i in ([base.ad.id] if base else []) if i in evidence_ids] or evidence_ids[:1]
    fallback = template_brief(scene_type, base, view, ok_conf, base_ids)
    if writer is None or not brief_cfg.get("enabled") or not hasattr(writer, "complete_json"):
        return fallback, "template"
    user = (f"Request: {question}\nScene type: {scene_type}\nBase ad: "
            f"{base.ad.id if base else 'none'}; copy: {(base.ad.copy if base else '') or ''}; CTA: "
            f"{(base.ad.cta if base else '') or ''}\nEvidence (source_id: detail):\n{evidence_text}\n"
            f"Prompt version: {brief_cfg['prompt_version']}")
    obj = writer.complete_json(str(brief_cfg["system_prompt"]), user, int(brief_cfg["max_tokens"]))
    errs = validate_brief(obj, set(evidence_ids), evidence_text + "\n" + question, scene_type) if obj is not None \
        else ["no valid JSON from the model"]
    if errs:
        return fallback | {"rejected": errs}, "template"
    return {k: (" ".join(obj[k].split()) if isinstance(obj[k], str) else obj[k]) for k in BRIEF_KEYS}, "model"


def brief_entry(brief: dict[str, Any]) -> dict[str, Any]:
    """Creative-recommendation entry for a new creative (null ad id, per the output field guide)."""
    kind = "still image" if brief["scene_type"] == "image" else "video"
    return {"ad_variant_id": None, "action": "make", "element": f"new {kind}",
            "proposed_change": (f"Make a new {kind}. Scene: {brief['scene']} Headline: \"{brief['headline']}\". "
                                f"Copy: \"{brief['copy']}\". CTA: \"{brief['cta']}\"."),
            "reference": brief["headline"], "evidence_ids": list(brief["evidence_ids"])}


def brief_json(brief: dict[str, Any]) -> str:
    """Stable JSON for the trace."""
    return json.dumps(brief, sort_keys=True, ensure_ascii=False)
