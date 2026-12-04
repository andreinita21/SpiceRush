"""Fixed facts about the HTTP contract of the game server.

These are part of the published API (README "REST API quick reference", Game Manual "API
Reference") and of the request validators in ``game-server/.../dto``. They are *not* game
parameters: map contents, balances, prices, limits per game and timing all come from the server
at runtime or from configuration.
"""

from __future__ import annotations

HEADER_API_KEY = "X-Api-Key"
HEADER_LIMIT_BUDGET = "X-Limit-Budget"
HEADER_RETRY_AFTER = "Retry-After"
#: Asking for JSON as well makes the server answer a refused stream with a proper 429 body
#: instead of an empty 500 (experiment E3).
STREAM_ACCEPT = "text/event-stream, application/json"

PATH_ME = "/teams/me"
PATH_STATE = "/game/state"
PATH_MAP = "/game/map"
PATH_SUPPLIERS = "/suppliers"
PATH_LEADERBOARD = "/leaderboard"
PATH_STREAM = "/stream"
PATH_BID = "/auction/bid"
PATH_CONTRACTS = "/contracts"


#: Labels under which the client keeps per-route latency; whoever reads a measurement uses these.
ROUTE_STATE = "GET /game/state"
ROUTE_BID = "POST /auction/bid"


def path_store(store_id: int) -> str:
    return f"/stores/{store_id}"


def path_pricing(store_id: int) -> str:
    return f"/stores/{store_id}/pricing"


def path_contract(contract_id: int) -> str:
    return f"/contracts/{contract_id}"


# Phases (GamePhase enum).
PHASE_LOBBY = "LOBBY"
PHASE_AUCTION = "AUCTION"
PHASE_PLAYING = "PLAYING"
PHASE_FINISHED = "FINISHED"
PHASES = (PHASE_LOBBY, PHASE_AUCTION, PHASE_PLAYING, PHASE_FINISHED)

# Contract statuses (ContractStatus enum).
CONTRACT_QUEUED = "QUEUED"
CONTRACT_ACTIVE = "ACTIVE"
CONTRACT_EXPIRED = "EXPIRED"
CONTRACT_CANCELLED = "CANCELLED"
LIVE_CONTRACT_STATUSES = (CONTRACT_QUEUED, CONTRACT_ACTIVE)

# Auction round statuses and outcomes as they appear in `auction` events.
ROUND_OPEN = "OPEN"
ROUND_CLOSED = "CLOSED"
WIN_HIGH_BIDDER = "HIGH_BIDDER"
WIN_FALLBACK = "FALLBACK"
WIN_NO_BIDS = "NO_BIDS"
WIN_NO_WINNER = "NO_WINNER"

# Classification values in leaderboards.
CLASS_DNQ = "DNQ"
CLASS_DNS = "DNS"
CLASS_DSQ = "DSQ"

# SSE event names.
EVENT_TICK = "tick"
EVENT_MARKET = "market"
EVENT_CONTRACTS = "contracts"
EVENT_AUCTION = "auction"
EVENT_ZONE_STATS = "zone-stats"
EVENT_HEARTBEAT = "heartbeat"

# Request-body bounds enforced by the server's validators (dto/PricingRequest, dto/ContractRequest).
# Bid bounds are per game and come from auctionSettings.minBid / maxBid.
MIN_RETAIL_PRICE = 1
MAX_RETAIL_PRICE = 1_000_000
MAX_OFFERED_PRICE = 1_000_000
MIN_CONTRACT_DURATION = 1
#: Upper validation bound of ``playingTicks`` (dto/GameInitRequest). No contract can be longer,
#: so a request above it is always refused by the duration check, before any money moves.
MAX_PLAYING_TICKS = 100_000

# Machine-readable rejection codes (GameRuleException and filters).
CODE_WRONG_PHASE = "WRONG_PHASE"
CODE_GAME_RESET = "GAME_RESET"
CODE_NOT_PARTICIPANT = "NOT_PARTICIPANT"
CODE_TEAM_CLASSIFIED = "TEAM_CLASSIFIED"
CODE_BID_RATE_LIMITED = "BID_RATE_LIMITED"
CODE_BID_TOO_LOW = "BID_TOO_LOW"
CODE_BID_OUT_OF_RANGE = "BID_OUT_OF_RANGE"
CODE_ALREADY_LEADING = "ALREADY_LEADING"
CODE_INSUFFICIENT_FUNDS = "INSUFFICIENT_FUNDS"
CODE_STORE_LIMIT_REACHED = "STORE_LIMIT_REACHED"
CODE_ROUND_EXPIRED = "ROUND_EXPIRED"
CODE_ROUND_CLOSED = "ROUND_CLOSED"
CODE_NO_OPEN_ROUND = "NO_OPEN_ROUND"
CODE_WRONG_ROUND = "WRONG_ROUND"
CODE_OUTSIDE_GAME_MAP = "OUTSIDE_GAME_MAP"
CODE_CONTRACT_LIMIT = "CONTRACT_LIMIT"
CODE_REQUEST_LIMIT = "REQUEST_LIMIT"
CODE_STREAM_RECONNECT_LIMIT = "STREAM_RECONNECT_LIMIT"
CODE_STREAM_BUSY = "STREAM_BUSY"
CODE_STREAM_CAPACITY = "STREAM_CAPACITY"

#: Rejections that mean "this round is over for bidding purposes".
ROUND_OVER_CODES = frozenset({CODE_ROUND_EXPIRED, CODE_ROUND_CLOSED, CODE_NO_OPEN_ROUND, CODE_WRONG_ROUND})

# X-Limit-Budget values (AuthenticatedRequestLimitFilter, ApiKeyFilter, AuctionBidFilter, SseService).
BUDGET_REQUESTS = "requests"
BUDGET_MUTATIONS = "mutations"
BUDGET_AUCTION_BID = "auction_bid"
BUDGET_AUTHENTICATION = "authentication"
BUDGET_FAILED_AUTHENTICATION = "failed_authentication"
BUDGET_STREAM_RECONNECTS = "stream_reconnects"
BUDGET_STREAM_ADMISSION = "stream_admission"
