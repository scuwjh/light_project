from jinja2 import Environment, BaseLoader, TemplateError
from typing import List, Dict, Any


class PromptService:
    """Jinja2-based prompt template rendering"""

    def __init__(self):
        self.env = Environment(loader=BaseLoader())

    def render_prompt(
        self,
        template: str,
        ctx: Dict[str, Any],
        response: Dict[str, Any],
        fewshots: List[Dict[str, Any]] = None,
        task_spec: Dict[str, Any] = None
    ) -> str:
        """
        Render Jinja2 template with context

        Args:
            template: Jinja2 template string
            ctx: Current context object
            response: Current response object
            fewshots: List of few-shot examples
            task_spec: Task's judge_output_spec

        Returns:
            Rendered prompt string

        Template variables:
        - ctx: Current context object
        - response: Current response object
        - fewshots: List of few-shot examples
        - task_spec: Task's judge_output_spec
        """
        try:
            template_obj = self.env.from_string(template)

            rendered = template_obj.render(
                ctx=ctx,
                response=response,
                fewshots=fewshots or [],
                task_spec=task_spec or {}
            )

            return rendered
        except TemplateError as e:
            raise Exception(f"Template rendering error: {str(e)}")

    def validate_template(self, template: str) -> bool:
        """
        Validate Jinja2 template syntax

        Args:
            template: Template string to validate

        Returns:
            True if valid, False otherwise
        """
        try:
            self.env.from_string(template)
            return True
        except TemplateError:
            return False
