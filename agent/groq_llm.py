"""Groq-hosted real LLM, adapted to the existing Anthropic-shaped agent protocol."""
import json
import os
from .llm import Reply

class GroqLLM:
    def __init__(self, model=None):
        from openai import OpenAI
        key = os.getenv('GROQ_API_KEY')
        if not key:
            raise RuntimeError('GROQ_API_KEY missing. Put it in .env (see .env.example).')
        self.model = model or os.getenv('GROQ_MODEL', 'openai/gpt-oss-20b')
        self.client = OpenAI(api_key=key, base_url='https://api.groq.com/openai/v1', timeout=45.0, max_retries=1)

    def next(self, system, messages, tool_specs):
        converted = [{'role':'system', 'content':system}]
        for msg in messages:
            if msg['role'] == 'assistant':
                parts = msg['content']
                calls = [p for p in parts if p['type']=='tool_use']
                item = {'role':'assistant','content':'\n'.join(p['text'] for p in parts if p['type']=='text') or None}
                if calls:
                    item['tool_calls'] = [{'id':p['id'], 'type':'function', 'function':{'name':p['name'], 'arguments':json.dumps(p['input'])}} for p in calls]
                converted.append(item)
            elif isinstance(msg['content'], str):
                converted.append({'role':'user','content':msg['content']})
            else:
                for part in msg['content']:
                    if part['type'] == 'tool_result':
                        converted.append({'role':'tool','tool_call_id':part['tool_use_id'], 'content':str(part['content'])})
                    elif part['type']=='text':
                        converted.append({'role':'user','content':part['text']})
        tools = [{'type':'function','function':{'name':t['name'], 'description':t['description'], 'parameters':t['input_schema']}} for t in tool_specs]
        response = self.client.chat.completions.create(model=self.model, messages=converted, tools=tools, tool_choice='auto', temperature=0)
        choice = response.choices[0].message
        calls = []
        for c in choice.tool_calls or []:
            try:
                args = json.loads(c.function.arguments or '{}')
            except json.JSONDecodeError:
                args = {}
            calls.append({'id':c.id,'name':c.function.name,'input':args})
        usage = response.usage
        return Reply(text=choice.content or '', tool_calls=calls,
                     tokens_in=usage.prompt_tokens if usage else 0,
                     tokens_out=usage.completion_tokens if usage else 0)
