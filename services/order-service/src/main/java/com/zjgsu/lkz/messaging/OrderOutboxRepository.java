package com.zjgsu.lkz.messaging;

import jakarta.persistence.LockModeType;
import java.time.Instant;
import java.util.List;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Query;

interface OrderOutboxRepository extends JpaRepository<OrderOutboxEntry, String> {
    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("""
            select e from OrderOutboxEntry e
            where e.publishedAt is null and e.nextAttemptAt <= :now
            order by e.nextAttemptAt, e.eventId
            """)
    List<OrderOutboxEntry> findDue(Instant now, Pageable page);
}
