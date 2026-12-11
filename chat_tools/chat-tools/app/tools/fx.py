import httpx

from app.schemas import ErApiResponse, ExchangeRateResult, GetExchangeRateArgs


class ExchangeRateTool:
    name = "get_exchange_rate"
    description = "Obtiene la tasa de cambio actual entre dos monedas ISO 4217."
    args_model = GetExchangeRateArgs

    def __init__(self, http: httpx.AsyncClient) -> None:
        self._http = http

    async def run(self, args: GetExchangeRateArgs) -> ExchangeRateResult:
        resp = await self._http.get(f"/latest/{args.base}")
        resp.raise_for_status()
        data = ErApiResponse.model_validate(resp.json())  # valida la respuesta externa

        if args.target not in data.rates:
            raise ValueError(f"Moneda {args.target} no soportada")

        return ExchangeRateResult(
            base=data.base_code,
            target=args.target,
            rate=data.rates[args.target],
            as_of=data.time_last_update_utc,
        )