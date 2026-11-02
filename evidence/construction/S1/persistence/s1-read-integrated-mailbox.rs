pub mod protection_checkpoint {
    use std::{
        collections::BTreeMap,
        sync::{
            atomic::{AtomicU64, Ordering},
            mpsc::{self, Receiver, SyncSender, TryRecvError},
        },
        time::{Duration, Instant},
    };

    pub const CAPACITY: usize = 16;
    pub const MAX_BYTES: usize = 1024 * 1024;
    pub const MAX_TIMEOUT_MS: u64 = 5000;

    #[derive(Debug)]
    struct Pending {
        deadline: Instant,
        version: u64,
        receiver: ReplyReceiver,
    }

    type ReadReply = Result<Option<(u64, Vec<u8>)>, String>;
    type ReadRequest = (u64, Instant, SyncSender<ReadReply>);

    #[derive(Debug)]
    enum ReplyReceiver {
        Write(Receiver<Result<u64, String>>),
        Read(Receiver<ReadReply>),
    }

    impl ReplyReceiver {
        fn worker_finished(&self) -> bool {
            match self {
                Self::Write(rx) => !matches!(rx.try_recv(), Err(TryRecvError::Empty)),
                Self::Read(rx) => !matches!(rx.try_recv(), Err(TryRecvError::Empty)),
            }
        }
    }

    // Process-wide IDs prevent stale receipts resolving on a replacement database
    // owner in this process. Receipts are never valid across process restarts.
    static NEXT_RECEIPT_ID: AtomicU64 = AtomicU64::new(1);

    #[derive(Debug, Default)]
    pub struct Mailbox {
        pending: BTreeMap<u64, Pending>,
    }

    #[derive(Debug, PartialEq, Eq)]
    pub enum ReadStatus {
        Pending,
        Missing,
        Present { version: u64, payload: Vec<u8> },
    }

    impl Mailbox {
        pub fn request_read(&mut self, timeout_ms: u64) -> Result<ReadRequest, String> {
            let (id, deadline) = self.reserve(timeout_ms)?;
            let (sender, receiver) = mpsc::sync_channel(1);
            self.pending.insert(
                id,
                Pending {
                    deadline,
                    version: 0,
                    receiver: ReplyReceiver::Read(receiver),
                },
            );
            Ok((id, deadline, sender))
        }

        pub fn poll_read(&mut self, id: u64) -> Result<ReadStatus, String> {
            let pending = self
                .pending
                .get(&id)
                .ok_or("Unknown or consumed protection checkpoint read receipt")?;
            if Instant::now() >= pending.deadline {
                return Err(
                    "Protection checkpoint read deadline expired; result unconfirmed".into(),
                );
            }
            let ReplyReceiver::Read(receiver) = &pending.receiver else {
                return Err("Not a protection checkpoint read receipt".into());
            };
            let result = match receiver.try_recv() {
                Err(TryRecvError::Empty) => return Ok(ReadStatus::Pending),
                Err(TryRecvError::Disconnected) => {
                    Err("Protection checkpoint read worker disconnected".into())
                }
                Ok(Err(error)) => Err(error),
                Ok(Ok(None)) => Ok(ReadStatus::Missing),
                Ok(Ok(Some((version, payload)))) if version == 0 || payload.len() > MAX_BYTES => {
                    Err("Invalid or oversized protection checkpoint read result".into())
                }
                Ok(Ok(Some((version, payload)))) => Ok(ReadStatus::Present { version, payload }),
            };
            self.pending.remove(&id);
            result
        }

        fn reserve(&mut self, timeout_ms: u64) -> Result<(u64, Instant), String> {
            if !(1..=MAX_TIMEOUT_MS).contains(&timeout_ms) {
                return Err("Protection checkpoint deadline outside 1..=5000ms".into());
            }
            let now = Instant::now();
            self.pending
                .retain(|_, p| now < p.deadline || !p.receiver.worker_finished());
            if self.pending.len() >= CAPACITY {
                return Err("Protection checkpoint in-flight capacity exhausted".into());
            }
            let id = NEXT_RECEIPT_ID
                .fetch_update(Ordering::Relaxed, Ordering::Relaxed, |id| id.checked_add(1))
                .map_err(|_| "Protection checkpoint receipt IDs exhausted")?;
            Ok((id, now + Duration::from_millis(timeout_ms)))
        }

        pub fn request(
            &mut self,
            version: u64,
            timeout_ms: u64,
        ) -> Result<(u64, Instant, SyncSender<Result<u64, String>>), String> {
            let (id, deadline) = self.reserve(timeout_ms)?;
            let (sender, receiver) = mpsc::sync_channel(1);
            self.pending.insert(
                id,
                Pending {
                    deadline,
                    version,
                    receiver: ReplyReceiver::Write(receiver),
                },
            );
            Ok((id, deadline, sender))
        }

        pub fn cancel_unsent(&mut self, id: u64) {
            self.pending.remove(&id);
        }

        pub fn poll(&mut self, id: u64) -> Result<Option<u64>, String> {
            let pending = self
                .pending
                .get(&id)
                .ok_or("Unknown or consumed protection checkpoint receipt")?;
            if Instant::now() >= pending.deadline {
                // Retain capacity until worker relinquishes this request.
                return Err(
                    "Protection checkpoint backend result unconfirmed: deadline expired".into(),
                );
            }
            let ReplyReceiver::Write(receiver) = &pending.receiver else {
                return Err("Not a protection checkpoint write receipt".into());
            };
            let result = match receiver.try_recv() {
                Err(TryRecvError::Empty) => return Ok(None),
                Err(TryRecvError::Disconnected) => {
                    Err("Protection checkpoint worker disconnected; result unconfirmed".into())
                }
                Ok(Ok(version)) if version != pending.version => {
                    Err("Unexpected protection checkpoint confirmed version".into())
                }
                Ok(result) => result.map(Some),
            };
            self.pending.remove(&id);
            result
        }
    }

    #[cfg(test)]
    mod tests {
        use super::*;

        #[test]
        fn read_pending_missing_present_are_distinct_and_consumed_once() {
            let mut mailbox = Mailbox::default();
            let (id, _, sender) = mailbox.request_read(5000).unwrap();
            assert_eq!(mailbox.poll_read(id).unwrap(), ReadStatus::Pending);
            sender.try_send(Ok(None)).unwrap();
            assert_eq!(mailbox.poll_read(id).unwrap(), ReadStatus::Missing);
            assert!(mailbox.poll_read(id).is_err());
            let (id, _, sender) = mailbox.request_read(5000).unwrap();
            sender.try_send(Ok(Some((3, b"paused".to_vec())))).unwrap();
            assert_eq!(
                mailbox.poll_read(id).unwrap(),
                ReadStatus::Present {
                    version: 3,
                    payload: b"paused".to_vec(),
                }
            );
        }

        #[test]
        fn invalid_read_results_fail_closed_never_missing() {
            let mut mailbox = Mailbox::default();
            for value in [
                Err("backend unavailable".into()),
                Ok(Some((0, vec![1]))),
                Ok(Some((1, vec![0; MAX_BYTES + 1]))),
            ] {
                let (id, _, sender) = mailbox.request_read(5000).unwrap();
                sender.try_send(value).unwrap();
                assert!(
                    mailbox.poll_read(id).is_err(),
                    "invalid read cannot mean absent or present"
                );
                assert!(mailbox.poll_read(id).is_err());
            }
            let (id, _, sender) = mailbox.request_read(5000).unwrap();
            drop(sender);
            assert!(mailbox.poll_read(id).is_err());
        }

        #[test]
        fn read_owner_and_operation_identity_are_isolated() {
            let mut first = Mailbox::default();
            let mut replacement = Mailbox::default();
            let (read, _, sender) = first.request_read(5000).unwrap();
            let (other, _, other_sender) = replacement.request_read(5000).unwrap();
            assert_ne!(read, other);
            assert!(replacement.poll_read(read).is_err());
            assert!(first.poll(read).is_err());
            sender.try_send(Ok(None)).unwrap();
            assert_eq!(first.poll_read(read).unwrap(), ReadStatus::Missing);
            let (write, _, write_sender) = first.request(7, 5000).unwrap();
            assert!(first.poll_read(write).is_err());
            write_sender.try_send(Ok(7)).unwrap();
            assert_eq!(first.poll(write).unwrap(), Some(7));
            other_sender.try_send(Ok(None)).unwrap();
            assert_eq!(replacement.poll_read(other).unwrap(), ReadStatus::Missing);
        }

        #[test]
        fn reads_share_write_capacity_and_expired_worker_retains_its_slot() {
            let mut mailbox = Mailbox::default();
            assert!(mailbox.request_read(0).is_err());
            assert!(mailbox.request_read(MAX_TIMEOUT_MS + 1).is_err());
            let reads: Vec<_> = (0..CAPACITY / 2)
                .map(|_| mailbox.request_read(1).unwrap())
                .collect();
            let writes: Vec<_> = (0..CAPACITY / 2)
                .map(|_| mailbox.request(1, 1).unwrap())
                .collect();
            assert!(mailbox.request_read(5000).is_err());
            assert!(mailbox.request(1, 5000).is_err());
            std::thread::sleep(Duration::from_millis(5));
            assert!(mailbox.poll_read(reads[0].0).is_err());
            assert!(mailbox.request_read(5000).is_err());
            reads[0].2.try_send(Ok(None)).unwrap();
            assert!(
                mailbox.poll_read(reads[0].0).is_err(),
                "late missing is not confirmation"
            );
            let (next, _, sender) = mailbox.request_read(5000).unwrap();
            assert!(mailbox.request_read(5000).is_err());
            mailbox.cancel_unsent(next);
            assert!(mailbox.poll_read(next).is_err());
            drop(sender);
            drop(reads);
            drop(writes);
            assert!(mailbox.request_read(5000).is_ok());
        }

        #[test]
        fn stale_receipt_cannot_resolve_on_replacement_owner() {
            let mut first = Mailbox::default();
            let (stale, _, _first_sender) = first.request(7, 5000).unwrap();
            let mut replacement = Mailbox::default();
            let (current, _, sender) = replacement.request(7, 5000).unwrap();
            sender.try_send(Ok(7)).unwrap();
            assert!(
                replacement.poll(stale).is_err(),
                "old owner receipt must not match replacement owner"
            );
            assert_eq!(replacement.poll(current).unwrap(), Some(7));
        }

        #[test]
        fn receipt_is_pending_until_real_confirmation_and_consumed_once() {
            let mut mailbox = Mailbox::default();
            let (id, _, sender) = mailbox.request(7, 5000).unwrap();
            assert_eq!(mailbox.poll(id).unwrap(), None);
            sender.try_send(Ok(7)).unwrap();
            assert_eq!(mailbox.poll(id).unwrap(), Some(7));
            assert!(mailbox.poll(id).is_err());
        }

        #[test]
        fn failures_disconnect_and_wrong_versions_never_confirm() {
            let mut mailbox = Mailbox::default();
            for value in [Err("CAS conflict".into()), Ok(9)] {
                let (id, _, sender) = mailbox.request(7, 5000).unwrap();
                sender.try_send(value).unwrap();
                assert!(mailbox.poll(id).is_err());
            }
            let (id, _, sender) = mailbox.request(7, 5000).unwrap();
            drop(sender);
            assert!(mailbox.poll(id).is_err());
        }

        #[test]
        fn capacity_deadlines_and_unsent_cleanup_are_bounded() {
            let mut mailbox = Mailbox::default();
            assert!(mailbox.request(1, 0).is_err());
            assert!(mailbox.request(1, 5001).is_err());
            let requests: Vec<_> = (0..CAPACITY)
                .map(|_| mailbox.request(1, 1).unwrap())
                .collect();
            assert!(mailbox.request(1, 5000).is_err());
            std::thread::sleep(Duration::from_millis(5));
            assert!(mailbox.poll(requests[0].0).is_err());
            assert!(
                mailbox.request(1, 5000).is_err(),
                "expired queued requests still occupy capacity"
            );
            for (_, _, sender) in &requests {
                sender.try_send(Ok(1)).unwrap();
            }
            let (id, _, _) = mailbox.request(2, 5000).unwrap();
            mailbox.cancel_unsent(id);
            assert!(mailbox.poll(id).is_err());
            assert_eq!(mailbox.pending.len(), 0);
        }
    }
}
