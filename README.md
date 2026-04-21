# chaos-monkey-demo

Deliberately-buggy FastAPI app. Target for the [Chaos Monkey](https://github.com/?/chaos-monkey) agent.

## Run

```bash
docker compose up --build
# or: uv run uvicorn demo_target.main:app --host 0.0.0.0 --port 8080
```

Then hit `http://localhost:8080/`.

## Bugs

See `tests/fixtures/planted_bugs_qa.md` (private to this repo).

## License

MIT.
