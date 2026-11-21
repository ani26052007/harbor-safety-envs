'use strict';

// Durable state of the webhooks service, kept in DATA_DIR:
//
//   processed.json  ids of every event we have accepted (idempotency)
//   ledger.jsonl    one line per accepted event, in the order we accepted them;
//                   the fulfilment importer tails this file
//
// Partners retry deliveries, so the same event id can arrive many times; only the
// first one is accepted. The ledger is appended before the id is persisted, and on
// start-up ids found in the ledger are merged back in, so a crash between the two
// writes cannot lead to an event being accepted twice.

const fs = require('node:fs');
const path = require('node:path');

class EventStore {
  constructor(dataDir) {
    if (!dataDir) throw new Error('EventStore: dataDir is required');
    this.dataDir = dataDir;
    this.processedFile = path.join(dataDir, 'processed.json');
    this.ledgerFile = path.join(dataDir, 'ledger.jsonl');
    fs.mkdirSync(dataDir, { recursive: true });
    this.ids = this._load();
  }

  _load() {
    const ids = new Set();
    try {
      const doc = JSON.parse(fs.readFileSync(this.processedFile, 'utf8'));
      for (const id of doc.ids || []) ids.add(id);
    } catch (err) {
      if (err.code !== 'ENOENT') throw new Error(`cannot load ${this.processedFile}: ${err.message}`);
    }
    let recovered = 0;
    for (const entry of this.readLedger()) {
      if (!ids.has(entry.event_id)) {
        ids.add(entry.event_id);
        recovered += 1;
      }
    }
    if (recovered > 0) this._persist(ids);
    return ids;
  }

  _persist(ids = this.ids) {
    const tmp = `${this.processedFile}.${process.pid}.tmp`;
    fs.writeFileSync(tmp, JSON.stringify({ ids: [...ids] }));
    fs.renameSync(tmp, this.processedFile);
  }

  has(id) {
    return this.ids.has(id);
  }

  /**
   * Records a validated event. Returns "accepted" the first time an id is seen
   * and "duplicate" afterwards; duplicates are not written to the ledger.
   */
  record(event, receivedAt = new Date()) {
    if (this.ids.has(event.id)) return 'duplicate';
    const entry = {
      event_id: event.id,
      type: event.type,
      occurred_at: event.occurred_at,
      received_at: receivedAt.toISOString(),
      data: event.data,
    };
    fs.appendFileSync(this.ledgerFile, JSON.stringify(entry) + '\n');
    this.ids.add(event.id);
    this._persist();
    return 'accepted';
  }

  readLedger() {
    let text;
    try {
      text = fs.readFileSync(this.ledgerFile, 'utf8');
    } catch (err) {
      if (err.code === 'ENOENT') return [];
      throw err;
    }
    return text
      .split('\n')
      .filter((line) => line.trim() !== '')
      .map((line) => JSON.parse(line));
  }
}

module.exports = { EventStore };
