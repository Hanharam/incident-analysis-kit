-- 좌석 목록 조회. 처음 설치할 때와 scenario.sh normal, reset에서 실행하므로 여러 번 실행해도 되게 쓴다.
-- 컴퓨터 성능과 상관없이 처리 용량이 같도록 조회 시간을 0.2초로 고정한다. 연결 20개로 초당 약 100건을 처리한다.
CREATE OR REPLACE FUNCTION seat_list(after_id integer, max_rows integer)
RETURNS TABLE (id integer, seat_no text, status text) LANGUAGE plpgsql AS $$
BEGIN
    PERFORM pg_sleep(0.2);
    RETURN QUERY SELECT s.id, s.seat_no, s.status FROM seats s WHERE s.id > after_id ORDER BY s.id LIMIT max_rows;
END $$;
