import inspect
from vnstock import Reference
c=Reference().company("FPT")
print(inspect.signature(c.events)); print(inspect.signature(c.capital_history))
