"""Capability A4: the Claude API behind `chat.Model`. The only file that knows the provider.

    pip install anthropic                                                      # only for the copilot; nothing else of the lab needs it
    Claude()                                                                   # the key is read on the server: ANTHROPIC_API_KEY

The key is never written into a file, a log or an answer. What is sent: the rules, the questions, and what the tools return, that is
names, counts and results; no drawing and no outline."""
from __future__ import annotations
from collections.abc import Sequence

from .chat import Call, Reply, Unavailable, Usage
from .tools import Tool

# $ for a million tokens: input, output, read from the cache, written to the cache (price list of 2026-12-10)
PRICES = {'claude-opus-5-6': (4.0, 20.0, 0.20, 5.0), 'claude-sonnet-5-6': (2.0, 10.0, 0.10, 2.5)}
DEAREST = (10.0, 50.0, 1.0, 12.5)        # for a model that is not in the list, such as one that stands in after a refusal: rather too much than too little
STOPS = {'end_turn': 'end', 'tool_use': 'calls', 'max_tokens': 'length', 'model_context_window_exceeded': 'length', 'refusal': 'refused'}


class Claude:
    def __init__(self, model: str = 'claude-opus-5-6', effort: str = 'medium', max_tokens: int = 16000, client=None):
        """client: an own `anthropic.Anthropic`; by default one is made that finds the key in the environment."""
        self.name, self.effort, self.max_tokens, self._client = model, effort, max_tokens, client

    @property
    def client(self):
        if self._client is None:
            try: import anthropic
            except ImportError as e: raise Unavailable('the package anthropic is not installed') from e
            try: self._client = anthropic.Anthropic()
            except anthropic.AnthropicError as e: raise Unavailable(f'no access to the API: {type(e).__name__}') from e
        return self._client

    def request(self, rules: str, tools: Sequence[Tool], history: Sequence[tuple[str, object]]) -> dict:
        """The same history gives the same request, and a longer one begins with it: the cache and the thinking blocks depend on that."""
        messages = []
        for kind, what in history:
            if kind == 'model': messages.append({'role': 'assistant', 'content': what})
            elif kind == 'results': messages.append({'role': 'user', 'content': [{'type': 'tool_result', 'tool_use_id': c.id, 'content': out, 'is_error': wrong} for c, out, wrong in what]})
            else: messages.append({'role': 'user', 'content': what})             # a question, or the check of the numbers
        return {'model': self.name, 'max_tokens': self.max_tokens, 'system': rules, 'messages': messages, 'output_config': {'effort': self.effort}, 'cache_control': {'type': 'ephemeral'},
                'tools': [{'name': t.name, 'description': t.description, 'input_schema': t.schema, 'strict': True} for t in tools],
                'betas': ['server-side-fallback-2026-07-01'], 'fallbacks': 'default'}

    def reply(self, rules: str, tools: Sequence[Tool], history: Sequence[tuple[str, object]]) -> Reply:
        client = self.client
        import anthropic
        try: r = client.beta.messages.create(**self.request(rules, tools, history))
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as e: raise Unavailable('the API refused the key') from e
        except anthropic.RateLimitError as e: raise Unavailable('too many requests: try again later') from e
        except anthropic.APIStatusError as e: raise Unavailable(f'the API answered {e.status_code}: {e.message}') from e
        except anthropic.APIConnectionError as e: raise Unavailable('the API cannot be reached') from e
        except (anthropic.AnthropicError, TypeError) as e: raise Unavailable(f'no access to the API: {type(e).__name__}') from e           # no key at all is found only here
        content = _kept(r.content)
        return Reply(STOPS.get(r.stop_reason, 'broken'), '\n\n'.join(b.text for b in content if b.type == 'text').strip(), tuple(Call(b.id, b.name, b.input) for b in content if b.type == 'tool_use'), content, _usage(r))


def _kept(content: list) -> list:
    """What goes back into the conversation. Where another model took over after a refusal, only the text of the first one counts:
    its calls were never finished and its thinking is not read by the other."""
    last = max((k for k, b in enumerate(content) if b.type == 'fallback'), default=-1)
    return [b for k, b in enumerate(content) if k >= last or b.type in ('text', 'fallback')]


def _usage(r) -> Usage:
    u, tried = r.usage, getattr(r.usage, 'iterations', None) or []
    parts = tried if any(x.type == 'fallback_message' for x in tried) else [u]              # the total leaves out an attempt that was declined
    total = lambda name: sum(getattr(x, name, 0) or 0 for x in parts)
    new, out, read, written = map(total, ('input_tokens', 'output_tokens', 'cache_read_input_tokens', 'cache_creation_input_tokens'))
    p = PRICES.get(r.model, DEAREST) if parts == [u] else DEAREST
    return Usage(new, out, read, written, (new * p[0] + out * p[1] + read * p[2] + written * p[3]) / 1e6, r.model)
