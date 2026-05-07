from sqlalchemy.orm import Session
from sqlalchemy import and_, func
from typing import List, Dict, Any, Optional
from app.models.evaluation import Evaluation
from app.models.ctx import Ctx
from app.models.response import Response
import random


class FewshotService:
    """Few-shot example sampling strategies"""

    def __init__(self, db: Session):
        self.db = db

    def sample_fewshots(
        self,
        task_id: str,
        k: int = 8,
        only_reviewed: bool = True,
        human_grades: Optional[List[int]] = None,
        recent_days: Optional[int] = None,
        exclude_eval_ids: Optional[List[str]] = None,
        strategy: str = "random"  # random | balanced | recent | diverse
    ) -> List[Dict[str, Any]]:
        """
        Sample K few-shot examples for prompt construction

        Args:
            task_id: Task ID
            k: Number of examples to sample
            only_reviewed: Only use evaluations with human_review
            human_grades: Filter by specific human grades
            recent_days: Only use evaluations from last N days
            exclude_eval_ids: Exclude specific evaluation IDs
            strategy: Sampling strategy

        Returns:
            List of few-shot examples

        Strategies:
        - random: Random sampling from filtered pool
        - balanced: Ensure grade distribution balance
        - recent: Prefer recent examples
        - diverse: Maximize ctx diversity (different ctx_ids)
        """
        # Base query
        query = self.db.query(Evaluation, Ctx, Response).join(
            Ctx, Evaluation.ctx_id == Ctx.ctx_id
        ).join(
            Response, Evaluation.resp_id == Response.resp_id
        )

        # Filters
        if only_reviewed:
            query = query.filter(Evaluation.human_review.isnot(None))

        if human_grades:
            # Extract grade from JSON field using MySQL JSON_EXTRACT
            grade_filter = func.json_extract(Evaluation.human_review, '$.grade').in_(human_grades)
            query = query.filter(grade_filter)

        if recent_days:
            from datetime import datetime, timedelta
            cutoff = datetime.utcnow() - timedelta(days=recent_days)
            cutoff_timestamp = int(cutoff.timestamp())
            query = query.filter(
                func.json_extract(Evaluation.meta, '$.created_at') >= cutoff_timestamp
            )

        if exclude_eval_ids:
            query = query.filter(~Evaluation.eval_id.in_(exclude_eval_ids))

        # Apply strategy
        if strategy == "random":
            results = query.all()
            if len(results) <= k:
                return self._format_fewshots(results)
            return self._format_fewshots(random.sample(results, k))

        elif strategy == "balanced":
            return self._balanced_sampling(query, k)

        elif strategy == "recent":
            results = query.order_by(
                func.json_extract(Evaluation.meta, '$.created_at').desc()
            ).limit(k).all()
            return self._format_fewshots(results)

        elif strategy == "diverse":
            return self._diverse_sampling(query, k)

        else:
            raise ValueError(f"Unknown strategy: {strategy}")

    def _balanced_sampling(self, query, k: int) -> List[Dict[str, Any]]:
        """Ensure balanced grade distribution in few-shots"""
        results = query.all()

        if not results:
            return []

        # Group by human grade
        grade_groups = {}
        for eval, ctx, resp in results:
            grade = eval.human_review.get('grade') if eval.human_review else None
            if grade is not None:
                if grade not in grade_groups:
                    grade_groups[grade] = []
                grade_groups[grade].append((eval, ctx, resp))

        if not grade_groups:
            return []

        # Sample evenly from each grade
        samples = []
        grades = list(grade_groups.keys())
        per_grade = k // len(grades)
        remainder = k % len(grades)

        for i, grade in enumerate(grades):
            count = per_grade + (1 if i < remainder else 0)
            group = grade_groups[grade]
            samples.extend(random.sample(group, min(count, len(group))))

        random.shuffle(samples)
        return self._format_fewshots(samples[:k])

    def _diverse_sampling(self, query, k: int) -> List[Dict[str, Any]]:
        """Maximize context diversity in few-shots"""
        results = query.all()

        if not results:
            return []

        # Group by ctx_id
        ctx_groups = {}
        for eval, ctx, resp in results:
            if ctx.ctx_id not in ctx_groups:
                ctx_groups[ctx.ctx_id] = []
            ctx_groups[ctx.ctx_id].append((eval, ctx, resp))

        # Sample one from each ctx until we have K
        samples = []
        ctx_ids = list(ctx_groups.keys())
        random.shuffle(ctx_ids)

        for ctx_id in ctx_ids:
            if len(samples) >= k:
                break
            samples.append(random.choice(ctx_groups[ctx_id]))

        return self._format_fewshots(samples)

    def _format_fewshots(
        self,
        samples: List[tuple]
    ) -> List[Dict[str, Any]]:
        """Format samples for prompt rendering"""
        formatted = []
        for eval, ctx, resp in samples:
            formatted.append({
                "ctx": {
                    "ctx_id": ctx.ctx_id,
                    "msc_prompt": ctx.msc_prompt,
                    "input": ctx.input,
                },
                "response": {
                    "resp_id": resp.resp_id,
                    "content": resp.content,
                },
                "grade": eval.human_review.get('grade') if eval.human_review else eval.grade,
                "note": eval.human_review.get('note') if eval.human_review else None,
                "raw_output": eval.raw_judge.get('output') if eval.raw_judge else None
            })
        return formatted
