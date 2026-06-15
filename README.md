# Workato Connector Creator

Automate the creation of [Workato](https://www.workato.com/) custom connectors.

`workato-connector-creator` is a small CLI that turns a concise spec — or an
existing **OpenAPI / Swagger** document — into a ready-to-edit `connector.rb`
that follows the [Workato Connector SDK](https://docs.workato.com/developing-connectors/sdk.html)
structure (connection, authorization, test, actions, `object_definitions`, …).

Instead of hand-writing repetitive connector boilerplate for every action, you
describe *what* the connector should do and let the tool generate idiomatic,
syntactically-valid Ruby that you can refine and ship.

---

## Features

- **Spec-driven generation** — write a short YAML/JSON spec, get a full `connector.rb`.
- **OpenAPI / Swagger import** — point it at an OpenAPI 3.x or Swagger 2.0 doc and
  it derives actions, input/output fields, path/query params, and request bodies.
- **Auth out of the box** — `none`, `basic`, `api_key`, `bearer`, `oauth2`, and `custom`.
- **Path & query handling** — `/items/{id}` becomes `get("/items/#{input['id']}")`,
  query fields become `.params(...)`, request bodies become `.payload(...)`.
- **Project scaffolding** — `init` creates a spec, a `Gemfile`, and a README so you
  can immediately test with `bundle exec workato exec test`.
- **Valid Ruby** — generated connectors pass `ruby -c` (verified in the test suite).

## Installation

Requires Python 3.9+.

```bash
# from a clone of this repo
pip install -e .

# or, once published
pip install workato-connector-creator
```

This installs two equivalent commands: `workato-connector-creator` and the
shorter alias `wcc`.

## Quick start

### 1. Scaffold a new connector project

```bash
wcc init "Acme API"
cd acme_api
# edit connector_spec.yaml ...
wcc generate connector_spec.yaml -o connector.rb
```

### 2. Generate from an existing connector spec

```bash
wcc generate examples/petstore_spec.yaml -o connector.rb
```

### 3. Import an OpenAPI / Swagger document

```bash
wcc from-openapi examples/petstore_openapi.yaml -o connector.rb --emit-spec spec.yaml
```

`--emit-spec` also writes the intermediate spec so you can tweak it by hand and
re-generate later.

### 4. Validate a spec without generating

```bash
wcc validate connector_spec.yaml
```

## Commands

| Command | Description |
| --- | --- |
| `wcc init NAME [--dir DIR]` | Scaffold a new connector project (spec + `Gemfile` + README). |
| `wcc generate SPEC [-o OUT]` | Generate `connector.rb` from a YAML/JSON spec. |
| `wcc from-openapi DOC [-o OUT] [--emit-spec PATH]` | Generate from an OpenAPI 3.x / Swagger 2.0 doc. |
| `wcc validate SPEC` | Validate a spec and report any errors. |

Use `-o -` to print the generated connector to stdout instead of a file.

## Connector spec reference

A spec is a YAML (or JSON) document:

```yaml
title: My API Connector          # required (alias: name)
identifier: my_api               # optional, derived from title if omitted
description: A custom connector.  # optional
base_uri: https://api.example.com # optional (alias: base_url)

auth:                             # optional, defaults to type: none
  type: api_key                   # none | basic | api_key | bearer | oauth2 | custom
  header_name: Authorization      # api_key/bearer: header to set
  prefix: "Bearer "               # api_key/bearer: value prefix
  # oauth2 only:
  authorization_url: https://.../authorize
  token_url: https://.../token
  scopes: [read, write]
  # custom only:
  apply: |                        # raw Ruby placed inside the apply lambda
    headers("X-Signature": sign(connection))

actions:
  - name: get_item               # required, normalized to snake_case
    title: Get item              # optional, humanized from name if omitted
    description: Fetch one item.  # optional
    method: get                  # get | post | put | patch | delete
    path: /items/{id}            # {param} placeholders become path inputs
    input:
      - name: id
        type: string             # string|integer|number|boolean|date|date_time|object|array
        optional: false
        location: path           # body (default) | query | path | header
        hint: The item ID.
        control_type: password   # optional Workato control type
    output:
      - name: id
        type: string
      - name: created_at
        type: date_time
```

### Field `location` semantics

- `path` — interpolated into the URL (`/items/#{input['id']}`).
- `query` — added via `.params(...)`.
- `body` (default) — added via `.payload(...)` for `post`/`put`/`patch`.
- `header` — reserved; common auth/content headers are filtered out on import.

## How it maps to the Workato SDK

The generated `connector.rb` is a single Ruby hash with the standard SDK keys:

```ruby
{
  title: "...",
  connection: { fields: [...], authorization: {...}, base_uri: ->(c){...} },
  test: ->(connection){ ... },
  actions: { action_name: { input_fields:, execute:, output_fields: } },
  triggers: {},
  object_definitions: {},
  pick_lists: {},
  methods: {}
}
```

It is a **starting point**: review authentication, the `test` lambda, pagination,
error handling, and field schemas before deploying.

## Testing the generated connector with the Workato SDK

The scaffolded project includes a `Gemfile`:

```bash
gem install bundler
bundle install
bundle exec workato exec test          # run your RSpec tests
bundle exec workato push               # push to your Workato workspace
```

See the [SDK CLI docs](https://docs.workato.com/developing-connectors/sdk/cli.html).

## Development

```bash
pip install -e ".[dev]"
python -m pytest          # runs unit + Ruby-syntax tests (Ruby tests skip if ruby is absent)
```

Project layout:

```
src/workato_connector_creator/
  models.py      # validated intermediate representation
  generator.py   # Ruby connector emitter
  openapi.py     # OpenAPI 3.x / Swagger 2.0 importer
  cli.py         # Click-based CLI
  io_utils.py    # YAML/JSON loading
  templates/     # spec + Gemfile templates used by `init`
examples/        # sample OpenAPI doc + generated spec/connector
tests/           # pytest suite
```

## License

[MIT](LICENSE)
