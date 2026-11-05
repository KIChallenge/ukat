"""Azure-reported token counters only. Missing measurements remain unknown."""
from pydantic import BaseModel


class UsageSummary(BaseModel):
    model_calls:int=0
    measured_calls:int=0
    prompt_tokens:int|None=0
    completion_tokens:int|None=0
    total_tokens:int|None=0
    cached_prompt_tokens:int|None=0
    cost_usd:float|None=None


class UsageMeter:
    def __init__(self):
        self.calls=[]

    def start_call(self):
        self.calls.append(None)
        return len(self.calls)-1

    def observe(self,index,payload):
        if not isinstance(payload,dict):
            return
        keys=('prompt_tokens','completion_tokens','total_tokens')
        values={k:payload.get(k) for k in keys}
        details=payload.get('prompt_tokens_details')
        values['cached_prompt_tokens']=details.get('cached_tokens') if isinstance(details,dict) else None
        if not any(v is not None for v in values.values()):
            return
        if any(v is not None and (type(v) is not int or not 0<=v<=1_000_000_000) for v in values.values()):
            return
        if all(values[k] is not None for k in keys) and values['prompt_tokens']+values['completion_tokens']!=values['total_tokens']:
            return
        if values['cached_prompt_tokens'] is not None and values['prompt_tokens'] is not None and values['cached_prompt_tokens']>values['prompt_tokens']:
            return
        self.calls[index]=values

    def summary(self):
        result={'model_calls':len(self.calls),'measured_calls':sum(c is not None for c in self.calls)}
        for key in ('prompt_tokens','completion_tokens','total_tokens','cached_prompt_tokens'):
            values=[c.get(key) if c else None for c in self.calls]
            result[key]=sum(values) if all(v is not None for v in values) else None
        return UsageSummary(**result)
