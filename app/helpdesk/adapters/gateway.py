from collections.abc import Iterator

from openai import OpenAI, OpenAIError

from ..ports import GatewayError, ModelGateway


class GatewayClient(ModelGateway):
    """Único componente que fala com o AI Gateway.

    O SDK não tenta de novo: retry, timeout e fallback ficam no gateway,
    para as tentativas não se multiplicarem.
    """

    def __init__(self, *, base_url: str, api_key: str, timeout: float):
        self._timeout = timeout
        self._client = OpenAI(base_url=base_url, api_key=api_key, max_retries=0, timeout=timeout)

    def complete(self, capability: str, task: str, content: str, *, timeout: float | None = None) -> str:
        try:
            response = self._client.chat.completions.create(
                model=capability,
                messages=[{"role": "user", "content": f"TASK: {task}\n{content}"}],
                timeout=self._timeout if timeout is None else timeout,
            )
        except OpenAIError as exc:
            raise GatewayError("O gateway não concluiu a chamada") from exc
        text = response.choices[0].message.content
        if text is None:
            raise GatewayError("O gateway devolveu uma resposta vazia")
        return text

    def stream(self, capability: str, task: str, content: str) -> Iterator[str]:
        try:
            chunks = self._client.chat.completions.create(
                model=capability,
                messages=[{"role": "user", "content": f"TASK: {task}\n{content}"}],
                stream=True,
                timeout=self._timeout,
            )
            for chunk in chunks:
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta.content
                if delta:
                    yield delta
        except OpenAIError as exc:
            raise GatewayError("O gateway interrompeu a geração") from exc
