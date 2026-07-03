CLUSTER_LABELS = {
    0: "technical issue",
    1: "billing issue",
    2: "account",
    3: "information request",
    4: "service_request",
    5: "escalation"
}

def get_cluster_label(cid):
    if cid is None or cid == -1:
        return None
    return CLUSTER_LABELS.get(cid)
