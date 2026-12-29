"""D-67: which schemas may use the Claude CLI's own structured output.

The schema travels in the stdin `initialize` request, never argv or a file. The API accepts
fewer schemas than Bridge does, and a schema the CLI cannot compile silently loses the tool,
so only shapes known to work are sent; everything else keeps the prompt-only path.
"""
import re

# D-68: json_object names no fields, so only "one JSON object" is enforced.
ANY_OBJECT={'type':'object'}
# D-69: without named fields, Haiku returns {} or wraps the answer in an invented key, and nothing
# can detect that. Only models measured to return the caller's own fields may use such a schema.
OPEN_OBJECT_MODELS={'anthropic/claude-opus-5.5','anthropic/claude-sonnet-5.5'}
# Each top-level field is a separate tool parameter; wide objects take about twice as long.
MAX_TOP_LEVEL=20
KEY=re.compile(r'[A-Za-z0-9_.-]{1,64}')
ANNOTATIONS={'$schema','title','description','default','examples'}
CHECKS={'type','enum','const','format','minimum','maximum','exclusiveMinimum','exclusiveMaximum','multipleOf',
        'minLength','maxLength','minItems','maxItems','uniqueItems','required'}
REJECTED=re.compile(r'API Error: 400\b.*input_schema',re.S)


def supported(schema,model):
    if not isinstance(schema,dict) or schema.get('type')!='object' or {'anyOf','oneOf','allOf'}&schema.keys():return False
    if not schema.get('properties') and model not in OPEN_OBJECT_MODELS:return False
    if len(schema.get('properties') or {})>MAX_TOP_LEVEL:return False
    stack=[schema]
    while stack:
        node=stack.pop()
        if not isinstance(node,dict):return False
        for word,value in node.items():
            if word=='properties':
                if not all(KEY.fullmatch(name) for name in value):return False
                stack.extend(value.values())
            elif word=='items':stack.append(value)
            elif word in ('anyOf','oneOf'):stack.extend(value)
            elif word=='additionalProperties':
                if not isinstance(value,bool):stack.append(value)
            elif word not in ANNOTATIONS and word not in CHECKS:return False
    return True


def initialize(schema):
    # The caller's $schema may name a dialect the CLI's validator does not load.
    return {'type':'control_request','request_id':'schema',
            'request':{'subtype':'initialize','jsonSchema':{k:v for k,v in schema.items() if k!='$schema'}}}
