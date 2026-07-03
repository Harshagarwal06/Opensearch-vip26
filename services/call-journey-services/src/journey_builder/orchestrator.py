import logging

from journey_builder.config import settings
from journey_builder.models import EnrichedSegment, JourneyDecision, PipelineScores
from journey_builder.classifiers.rule_classifier import RuleStageClassifier
from journey_builder.classifiers.ml_classifier import MLStageClassifier
from journey_builder.classifiers.embedding_classifier import EmbeddingSimilarityClassifier
from journey_builder.classifiers.llm_classifier import LLMFallbackClassifier
from journey_builder.engines.state_machine import JourneyStateMachine
from journey_builder.engines.confidence_engine import ConfidenceEngine
from journey_builder.engines.llm_gate import LLMGate, DecisionContext
from journey_builder.engines.llm_budget import LLMBudgetController
from journey_builder.engines.risk_engine import RiskEngine
from journey_builder.engines.causal_engine import CausalEngine
from journey_builder.engines.rl_engine import RLNextBestActionEngine
from journey_builder.integrations.opensearch_client import OpenSearchClient
from journey_builder.integrations.feature_store import FeatureStoreClient
from journey_builder.stream.kafka_publisher import KafkaPublisher
from observability.async_tracing import async_span
from observability.kafka_propagation import inject_trace_payload_fields
from observability.trace_store import get_trace_context

log = logging.getLogger(__name__)


class JourneyPipelineOrchestrator:
    def __init__(self, rule_classifier, ml_classifier, embedding_classifier, fsm, confidence_engine, llm_gate, llm_budget, llm_classifier, risk_engine, causal_engine, rl_engine, feature_store, opensearch, kafka):
        self.rule_classifier = rule_classifier
        self.ml_classifier = ml_classifier
        self.embedding_classifier = embedding_classifier
        self.fsm = fsm
        self.confidence_engine = confidence_engine
        self.llm_gate = llm_gate
        self.llm_budget = llm_budget
        self.llm_classifier = llm_classifier
        self.risk_engine = risk_engine
        self.causal_engine = causal_engine
        self.rl_engine = rl_engine
        self.feature_store = feature_store
        self.opensearch = opensearch
        self.kafka = kafka

    @staticmethod
    def _has_conflict(*stages: str) -> bool:
        known = [s for s in stages if s and s != "unknown"]
        return len(set(known)) > 1

    @staticmethod
    def _resolve_candidate(rule, rule_conf, ml, ml_conf, emb, emb_conf) -> str:
        candidates = [(rule, rule_conf), (ml, ml_conf), (emb, emb_conf)]
        candidates = [c for c in candidates if c[0] != "unknown"]
        if not candidates:
            return "unknown"
        return max(candidates, key=lambda x: x[1])[0]

    async def classify_segment(self, segment: EnrichedSegment, previous_stage: str, repeated_unknown_count: int) -> JourneyDecision:
        async with async_span("journey.classify_segment", tenant_id=segment.tenant_id, call_id=segment.call_id, segment_id=segment.segment_id):
            ctx = get_trace_context()
            rule_stage, rule_conf = self.rule_classifier.predict(segment)
            ml_stage, ml_conf = self.ml_classifier.predict(segment)
            emb_stage, emb_conf = await self.embedding_classifier.predict(segment)

            candidate = self._resolve_candidate(rule_stage, rule_conf, ml_stage, ml_conf, emb_stage, emb_conf)
            fsm_stage, fsm_conf = self.fsm.transition(previous_stage, candidate)
            final_conf = self.confidence_engine.calculate(rule_conf, ml_conf, emb_conf, fsm_conf)
            conflict = self._has_conflict(rule_stage, ml_stage, emb_stage)

            decision_context = DecisionContext(
                stage=fsm_stage,
                final_confidence=final_conf,
                has_conflicting_signals=conflict,
                risk_score=segment.risk_score,
                is_high_value_customer=segment.is_high_value_customer,
                repeated_unknown_stage_count=repeated_unknown_count,
            )

            llm_used = False
            needs_review = False
            reason = None
            llm_conf = None
            final_stage = fsm_stage
            classification_path = "cheap_path"

            if self.llm_gate.should_use_llm(decision_context) and self.llm_budget.allow(segment.tenant_id):
                async with async_span("journey.llm_fallback", tenant_id=segment.tenant_id, call_id=segment.call_id, segment_id=segment.segment_id):
                    llm_result = await self.llm_classifier.predict(segment, previous_stage)
                final_stage = llm_result["stage"]
                final_conf = float(llm_result["confidence"])
                llm_conf = final_conf
                llm_used = True
                needs_review = True
                reason = llm_result.get("reason")
                classification_path = "llm_fallback"

            risk = self.risk_engine.evaluate(segment.sentiment_score, final_stage)
            causal = self.causal_engine.analyze(segment.text, final_stage, segment.sentiment_score)
            action = self.rl_engine.recommend(final_stage, segment.sentiment_score, risk["level"])

            return JourneyDecision(
                tenant_id=segment.tenant_id,
                call_id=segment.call_id,
                segment_id=segment.segment_id,
                text=segment.text,
                stage=final_stage,
                confidence=final_conf,
                classification_path=classification_path,
                pipeline_scores=PipelineScores(rule=rule_conf, ml=ml_conf, embedding=emb_conf, fsm=fsm_conf, llm=llm_conf),
                llm_used=llm_used,
                needs_review=needs_review,
                reason=reason,
                trace_id=ctx.trace_id,
                risk=risk,
                causal_insight=causal,
                next_best_action=action,
            )

    async def process_segments(self, segments: list[EnrichedSegment]) -> list[JourneyDecision]:
        async with async_span("journey.process_segments", segment_count=len(segments)):
            previous_stage = "start"
            repeated_unknown = 0
            decisions: list[JourneyDecision] = []

            for segment in segments:
                decision = await self.classify_segment(segment, previous_stage, repeated_unknown)
                previous_stage = decision.stage
                repeated_unknown = repeated_unknown + 1 if decision.stage == "unknown" else 0
                decisions.append(decision)

                doc = inject_trace_payload_fields(decision.model_dump())
                await self.feature_store.put(decision.tenant_id, f"journey:{decision.call_id}:{decision.segment_id}", doc, ttl=3600)
                await self.opensearch.index_event(doc)
                await self.kafka.publish(settings.kafka_output_topic, doc, tenant_id=decision.tenant_id, call_id=decision.call_id)

                if decision.llm_used:
                    await self.kafka.publish(settings.kafka_llm_audit_topic, doc, tenant_id=decision.tenant_id, call_id=decision.call_id)
                if decision.needs_review:
                    await self.kafka.publish(settings.kafka_review_topic, doc, tenant_id=decision.tenant_id, call_id=decision.call_id)

                log.info("journey_decision_created", extra={
                    "tenant_id": decision.tenant_id,
                    "call_id": decision.call_id,
                    "segment_id": decision.segment_id,
                    "stage": decision.stage,
                    "llm_used": decision.llm_used,
                    "classification_path": decision.classification_path,
                })

            return decisions


def build_default_orchestrator() -> JourneyPipelineOrchestrator:
    opensearch = OpenSearchClient()
    kafka = KafkaPublisher(service_name=settings.service_name)
    return JourneyPipelineOrchestrator(
        rule_classifier=RuleStageClassifier(),
        ml_classifier=MLStageClassifier(),
        embedding_classifier=EmbeddingSimilarityClassifier(opensearch),
        fsm=JourneyStateMachine(),
        confidence_engine=ConfidenceEngine(),
        llm_gate=LLMGate(settings.llm_confidence_threshold),
        llm_budget=LLMBudgetController(settings.llm_max_rate),
        llm_classifier=LLMFallbackClassifier(),
        risk_engine=RiskEngine(),
        causal_engine=CausalEngine(),
        rl_engine=RLNextBestActionEngine(),
        feature_store=FeatureStoreClient(),
        opensearch=opensearch,
        kafka=kafka,
    )
