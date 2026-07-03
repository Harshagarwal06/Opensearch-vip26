def classify_intent(text):
    # Dummy implementation for intent classification
    # returns (intent_name, confidence)
    return "general", 1.0

def intent_changed(text1, text2):
    # returns (has_changed, confidence, intent1, intent2)
    i1, c1 = classify_intent(text1)
    i2, c2 = classify_intent(text2)
    changed = (i1 != i2)
    return changed, min(c1, c2), i1, i2