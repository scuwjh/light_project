import asyncio
import time
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session

from app.services.llm_service import LLMService
from app.services.grade_parser import GradeParser
from app.models.ctx import Ctx
from app.models.response import Response
from app.models.config import SystemConfig
from app.models.evaluation import Evaluation
from app.models.task import Task
from app.models.human_annotation import HumanAnnotation
from app.utils import generate_uuid


class JudgmentService:
    """Service for judging responses using LLM"""

    def __init__(self):
        self.llm_service = LLMService()
        self.grade_parser = GradeParser()

    def build_prompt(
        self,
        ctx: Ctx,
        response: Response,
        prompt_template: Optional[str],
        prompt_content: Optional[str],
        grade_scale: Optional[str] = None
    ) -> str:
        """
        Build prompt for judgment.

        Priority: Use user's prompt_content if provided, else judger's prompt_template.
        """
        # Use user's custom prompt if provided
        if prompt_content and prompt_content.strip():
            base_prompt = prompt_content
        elif prompt_template:
            base_prompt = prompt_template
        else:
            # Fallback default prompt
            base_prompt = """You are an expert judge evaluating the quality of AI responses.

Given the conversation context and a response, please evaluate it based on the following criteria:
- Accuracy and correctness
- Helpfulness and relevance
- Clarity and coherence
- Tone and professionalism

Provide your evaluation in JSON format:
{
  "grade": "<score>",
  "reasoning": "<detailed explanation>"
}"""

        # Format conversation from msc_dict
        conversation_lines = []
        if isinstance(ctx.input, dict) and "msc_dict" in ctx.input:
            msc_dict = ctx.input["msc_dict"]
            for msg in msc_dict:
                from_user = msg.get("from_user", False)
                text = msg.get("text", "")
                role = "User" if from_user else "Assistant"
                conversation_lines.append(f"{role}: {text}")

        conversation = "\n".join(conversation_lines) if conversation_lines else ctx.msc_prompt

        # Replace variables in prompt
        prompt = base_prompt
        prompt = prompt.replace("{conversation}", conversation)
        prompt = prompt.replace("{response_content}", response.content)
        if grade_scale:
            prompt = prompt.replace("{grade_scale}", grade_scale)

        # Add the conversation and response if they're not already in the prompt
        if "{conversation}" not in base_prompt:
            prompt += f"\n\n**Conversation:**\n{conversation}"
        if "{response_content}" not in base_prompt:
            prompt += f"\n\n**Response to Evaluate:**\n{response.content}"

        return prompt

    async def call_llm_for_judgment(
        self,
        prompt: str,
        llm_backend: Dict[str, Any],
        temperature: float
    ) -> Dict[str, Any]:
        """
        Call LLM API for judgment.

        Args:
            prompt: The complete prompt
            llm_backend: Judger's LLM backend config
            temperature: User's configured temperature

        Returns:
            {output: str, usage: dict, model: str}
        """
        model = llm_backend.get("model", "gpt-4")
        api_base = llm_backend.get("api_base")
        api_key = llm_backend.get("api_key")  # Extract API key from judger config
        params = llm_backend.get("params", {})

        # Override temperature with user's configuration
        max_tokens = params.get("max_tokens", 2000)
        top_p = params.get("top_p", 1.0)

        # Temporarily override api_base and api_key if needed
        original_api_base = self.llm_service.api_base
        original_api_key = self.llm_service.api_key

        if api_base:
            self.llm_service.api_base = api_base
        if api_key:  # Also override api_key from judger's config
            self.llm_service.api_key = api_key

        try:
            result = await self.llm_service.call_llm(
                prompt=prompt,
                model=model,
                temperature=temperature,
                top_p=top_p,
                max_tokens=max_tokens
            )
            return result
        finally:
            # Restore original api_base and api_key
            self.llm_service.api_base = original_api_base
            self.llm_service.api_key = original_api_key

    def parse_judgment(
        self,
        llm_output: str,
        judge_output_spec: Optional[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Parse LLM output to extract grade and reasoning.

        Args:
            llm_output: Raw LLM output
            judge_output_spec: Task's judge_output_spec

        Returns:
            {grade, reasoning, parsed_data, success, error}
        """
        if not judge_output_spec:
            # Fallback: try to parse as JSON
            judge_output_spec = {
                "grade_field_path": "$.grade",
                "grade_type": "string"
            }

        # Extract parsing parameters
        grade_field_path = judge_output_spec.get("grade_field_path", "$.grade")
        json_schema = judge_output_spec.get("json_schema")

        # Try parsing methods in order
        # 1. Try json_schema first
        result = self.grade_parser.parse_grade(
            llm_output=llm_output,
            method="json_schema",
            extract_path=grade_field_path,
            json_schema=json_schema
        )

        if result["success"]:
            # Extract reasoning from parsed JSON
            reasoning = None
            if result["raw_parsed"]:
                # Try common reasoning field names
                for key in ["reasoning", "reason", "explanation", "rationale"]:
                    if key in result["raw_parsed"]:
                        reasoning = result["raw_parsed"][key]
                        break

            # If no reasoning found, use full output
            if not reasoning:
                reasoning = llm_output

            return {
                "grade": result["grade"],
                "reasoning": reasoning,
                "parsed_data": result["raw_parsed"],
                "success": True,
                "error": None
            }

        # 2. Try alternative field names (score, rating, etc.)
        # Some prompts may use different field names than the task expects
        import json
        try:
            parsed_json = json.loads(llm_output)
            grade = None

            # Try common alternative field names for grade
            for field_name in ["score", "rating", "grade", "value", "level"]:
                if field_name in parsed_json:
                    grade = parsed_json[field_name]
                    break

            if grade is not None:
                # Extract reasoning
                reasoning = None
                for key in ["reasoning", "reason", "explanation", "rationale", "comment"]:
                    if key in parsed_json:
                        reasoning = parsed_json[key]
                        break

                if not reasoning:
                    reasoning = llm_output

                return {
                    "grade": grade,
                    "reasoning": reasoning,
                    "parsed_data": parsed_json,
                    "success": True,
                    "error": None
                }
        except (json.JSONDecodeError, ValueError):
            pass

        # 3. Fallback to regex
        result = self.grade_parser.parse_grade(
            llm_output=llm_output,
            method="regex",
            extract_path=grade_field_path,
            regex_pattern=r'"(?:grade|score|rating)"[:\s]*"?([^",}\s]+)"?'
        )

        if result["success"]:
            return {
                "grade": result["grade"],
                "reasoning": llm_output,
                "parsed_data": result["raw_parsed"],
                "success": True,
                "error": None
            }

        # 4. Last resort: custom parsing
        result = self.grade_parser.parse_grade(
            llm_output=llm_output,
            method="custom",
            extract_path=grade_field_path
        )

        return {
            "grade": result.get("grade"),
            "reasoning": llm_output,
            "parsed_data": result.get("raw_parsed"),
            "success": result["success"],
            "error": result.get("error") if not result["success"] else None
        }

    async def judge_single_async(
        self,
        resp_id: str,
        ctx_id: str,
        judger_config: Dict[str, Any],
        db: Session,
        task: Optional[Task] = None
    ) -> Dict[str, Any]:
        """
        Judge a single response with one judger (async).

        Args:
            resp_id: Response ID
            ctx_id: Context ID
            judger_config: {judger_id, temperature, prompt_template_id, prompt_content}
            db: Database session
            task: Optional Task object for judge_output_spec

        Returns:
            {judger, score, reasoning, config, error}
        """
        judger_id = judger_config.get("judger_id")
        temperature = judger_config.get("temperature", 0.7)
        prompt_content = judger_config.get("prompt_content")

        try:
            # Query judger from SystemConfig
            judger = db.query(SystemConfig).filter(
                SystemConfig.config_type == "judger",
                SystemConfig.config_key == judger_id
            ).first()

            if not judger:
                return {
                    "judger": judger_id,
                    "score": None,
                    "reasoning": f"Judger not found: {judger_id}",
                    "config": {"temperature": temperature},
                    "error": "Judger not found"
                }

            # Extract judger configuration
            judger_value = judger.config_value
            llm_backend = judger_value.get("llm_backend", {})
            prompt_template = judger_value.get("prompt_template")

            # Query context and response
            ctx = db.query(Ctx).filter(Ctx.ctx_id == ctx_id).first()
            response = db.query(Response).filter(Response.resp_id == resp_id).first()

            if not ctx or not response:
                return {
                    "judger": judger_id,
                    "score": None,
                    "reasoning": "Context or response not found",
                    "config": {"temperature": temperature},
                    "error": "Context or response not found"
                }

            # Get grade scale from task if available
            grade_scale = None
            judge_output_spec = None
            if task and task.judge_output_spec:
                judge_output_spec = task.judge_output_spec
                grade_scale = judge_output_spec.get("grade_scale")

            # Build prompt
            prompt = self.build_prompt(
                ctx=ctx,
                response=response,
                prompt_template=prompt_template,
                prompt_content=prompt_content,
                grade_scale=grade_scale
            )

            # Call LLM
            llm_result = await self.call_llm_for_judgment(
                prompt=prompt,
                llm_backend=llm_backend,
                temperature=temperature
            )

            llm_output = llm_result["output"]

            # Parse judgment
            parse_result = self.parse_judgment(
                llm_output=llm_output,
                judge_output_spec=judge_output_spec
            )

            # Create Evaluation record
            evaluation = Evaluation(
                eval_id=generate_uuid(),
                ctx_id=ctx_id,
                resp_id=resp_id,
                judger_id=judger_id,
                raw_judge={"output": llm_output},
                grade_parse={
                    "method": "json_schema",
                    "schema_version": "v1",
                    "extract_path": judge_output_spec.get("grade_field_path", "$.grade") if judge_output_spec else "$.grade",
                    "raw_parsed": parse_result.get("parsed_data")
                },
                grade=parse_result.get("grade"),
                human_review=None,
                meta={
                    "created_at": int(time.time()),
                    "model": llm_result.get("model"),
                    "temperature": temperature,
                    "prompt_content": prompt_content if prompt_content else None,  # Save prompt if user provided custom prompt
                    "prompt_template": prompt_template if not prompt_content else None,  # Save template if using default
                    "usage": llm_result.get("usage", {}),
                    "parse_success": parse_result["success"]
                }
            )

            db.add(evaluation)
            db.commit()
            db.refresh(evaluation)

            return {
                "judger": judger_id,
                "score": parse_result.get("grade"),
                "reasoning": parse_result.get("reasoning", llm_output),
                "config": {
                    "temperature": temperature,
                    "prompt_template_id": judger_config.get("prompt_template_id")
                },
                "error": parse_result.get("error")
            }

        except Exception as e:
            # Rollback on error
            db.rollback()

            return {
                "judger": judger_id,
                "score": None,
                "reasoning": f"Error during judgment: {str(e)}",
                "config": {"temperature": temperature},
                "error": str(e)
            }

    async def judge_all_async(
        self,
        resp_id: str,
        ctx_id: str,
        judger_configs: List[Dict[str, Any]],
        db: Session
    ) -> List[Dict[str, Any]]:
        """
        Judge a response with multiple judgers concurrently.

        Args:
            resp_id: Response ID
            ctx_id: Context ID
            judger_configs: List of judger configurations
            db: Database session

        Returns:
            List of judgment results
        """
        # Find task to get judge_output_spec
        task = db.query(Task).filter(
            Task.ctx_ids.contains([ctx_id])
        ).first()

        # Limit concurrency to avoid overwhelming the API
        semaphore = asyncio.Semaphore(5)

        async def judge_with_semaphore(judger_config):
            async with semaphore:
                return await self.judge_single_async(
                    resp_id=resp_id,
                    ctx_id=ctx_id,
                    judger_config=judger_config,
                    db=db,
                    task=task
                )

        # Execute all judgments concurrently
        tasks = [judge_with_semaphore(config) for config in judger_configs]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Handle any exceptions
        formatted_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                formatted_results.append({
                    "judger": judger_configs[i].get("judger_id"),
                    "score": None,
                    "reasoning": f"Exception: {str(result)}",
                    "config": {"temperature": judger_configs[i].get("temperature", 0.7)},
                    "error": str(result)
                })
            else:
                formatted_results.append(result)

        return formatted_results
