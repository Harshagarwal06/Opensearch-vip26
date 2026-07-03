"""Confidence scoring for segment merge decisions."""


def compute_confidence(similarity, intent_consistent, classifier_confidence, merged_length):
    """Compute a merge-confidence score from similarity, intent consistency, and text length."""
    if merged_length > 700:
        penalty = 0.22
    elif merged_length > 480:
        penalty = 0.12
    elif merged_length > 320:
        penalty = 0.05
    else:
        penalty = 0.0
    intent_score = 1.0 if intent_consistent else 0.0
    score = (0.55 * similarity + 0.25 * intent_score + 0.20 * classifier_confidence) - penalty
    return max(0.0, min(1.0, score))
