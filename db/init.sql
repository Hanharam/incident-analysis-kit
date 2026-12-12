-- 컨테이너를 처음 만들 때 한 번 실행된다.
\set ON_ERROR_STOP on
\getenv app_password TICKET_APP_PASSWORD
\getenv reader_password OPS_READER_PASSWORD

CREATE TABLE deployments (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    service     text        NOT NULL,
    version     text        NOT NULL,
    deployed_at timestamptz NOT NULL DEFAULT now(),
    description text        NOT NULL
);

CREATE TABLE seats (
    id      integer PRIMARY KEY,
    seat_no text NOT NULL UNIQUE,
    status  text NOT NULL DEFAULT 'available' CHECK (status IN ('available', 'held', 'sold'))
);

-- 좌석 중복 판매를 재현해야 하므로 seat_id에 중복 금지 조건을 걸지 않는다.
CREATE TABLE reservations (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    seat_id    integer     NOT NULL REFERENCES seats (id),
    status     text        NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'paid', 'failed')),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ON reservations (status);

-- 실행 중인 장애와 앱 버전. 한 행만 둔다. scenario 0은 정상 상태.
CREATE TABLE demo_state (
    only_row    boolean PRIMARY KEY DEFAULT true CHECK (only_row),
    scenario    integer NOT NULL,
    app_version text    NOT NULL
);

-- 처음 상태로 되돌린다. 설치할 때와 scenario.sh reset에서 함께 쓴다.
CREATE PROCEDURE reset_demo() LANGUAGE sql AS $$
    TRUNCATE deployments, seats, reservations, demo_state RESTART IDENTITY;
    INSERT INTO seats (id, seat_no)
        SELECT n, chr(65 + (n - 1) / 500) || '-' || lpad(((n - 1) % 500 + 1)::text, 3, '0')
        FROM generate_series(1, 5000) AS n;
    INSERT INTO deployments (service, version, deployed_at, description) VALUES
        ('ticket-api', 'v1.3.2', now() - interval '6 days', '좌석 목록 응답에 구역 정보 추가'),
        ('ticket-api', 'v1.4.0', now() - interval '2 days', '결제 응답 형식 정리');
    INSERT INTO demo_state (scenario, app_version) VALUES (0, 'v1.4.0');
$$;
CALL reset_demo();

-- 예매 API용 계정
CREATE ROLE ticket_app LOGIN PASSWORD :'app_password';
GRANT SELECT, UPDATE ON seats TO ticket_app;
GRANT SELECT, INSERT, UPDATE ON reservations TO ticket_app;
GRANT SELECT ON demo_state TO ticket_app;

-- MCP 서버용 조회 전용 계정. 배포 이력만 볼 수 있다.
CREATE ROLE ops_reader LOGIN PASSWORD :'reader_password' CONNECTION LIMIT 10;
ALTER ROLE ops_reader SET default_transaction_read_only = on;
GRANT SELECT ON deployments TO ops_reader;

REVOKE TEMPORARY ON DATABASE tickets FROM PUBLIC;
REVOKE EXECUTE ON PROCEDURE reset_demo() FROM PUBLIC;
