"""Query-string parameters several REST routers share."""

from typing import Annotated

from fastapi import Query

SearchText = Annotated[str, Query(max_length=200)]
Limit = Annotated[int, Query(ge=1, le=50)]
Offset = Annotated[int, Query(ge=0, le=10000)]
CompanyFilter = Annotated[str, Query(pattern=r"^(?:[0-9]{11})?$")]
