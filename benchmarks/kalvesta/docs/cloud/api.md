---
title: Brimloop Cloud API
tags: [cloud, api, developers]
lang: en
audience: public
---
# Brimloop Cloud API

The API gives read access to readings and write access to schedules and relays.

## Authentication

Create an API key in the app under Settings > Developer. Send it in the `X-Brim-Key` header with every request. Keys do not expire, but can be revoked at any time.

```http
GET /v2/hubs HTTP/1.1
Host: api.brimloop.example
X-Brim-Key: bk_live_xxxxxxxx
```

## Rate limits

Rate limits depend on your Brimloop Cloud plan. When you exceed the limit, the API answers with status 429 and a `Retry-After` header in seconds.

## Endpoints

### Hubs

- `GET /v2/hubs` lists your hubs
- `GET /v2/hubs/{hub_id}` returns one hub with its firmware version and status light colour

### Readings

`GET /v2/hubs/{hub_id}/readings` returns sensor readings, newest first.

#### Pagination

Results come in pages of 500 readings. Pass the `next_cursor` value from a response as the `cursor` parameter to get the next page.

#### Example

```python
import requests

response = requests.get(
    "https://api.brimloop.example/v2/hubs/h_123/readings",
    headers={"X-Brim-Key": "bk_live_xxxxxxxx"},
    params={"sensor": "soil", "since": "2026-01-01"},
)
```

### Relays

`POST /v2/hubs/{hub_id}/relays/{number}` switches a relay. The body is `{"state": "on"}` or `{"state": "off"}`, with an optional `duration_s` after which the relay switches back.

## Versioning

Version 1 of the API was switched off on 31 January 2026.
