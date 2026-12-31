// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @title TraceabilityRegistry
/// @notice On-chain anchor for supply-chain batches and custody events.
/// @dev UNAUDITED, educational/testnet only. Do not deploy to mainnet or
///      hold value without an independent security audit. The Python service
///      in this repo is the system of record; this contract anchors hashes
///      (e.g. the audit-log head hash) so history can be verified publicly
///      without putting personal/commercial data on-chain.
contract TraceabilityRegistry {
    address public owner;
    address public pendingOwner;
    mapping(address => bool) public registrars;

    struct Batch {
        bytes32 productHash;   // hash of off-chain product record
        address supplier;
        uint64 manufacturedAt;
        bool recalled;
        bool exists;
    }

    mapping(bytes32 => Batch) public batches;          // batchId hash => Batch
    mapping(bytes32 => bytes32) public auditHead;      // batchId hash => latest audit hash
    mapping(bytes32 => uint256) public custodyCount;   // batchId hash => events anchored

    event RegistrarUpdated(address indexed account, bool enabled);
    event OwnershipTransferred(address indexed from, address indexed to);
    event BatchRegistered(bytes32 indexed batchId, bytes32 productHash, address indexed supplier);
    event CustodyAnchored(bytes32 indexed batchId, bytes32 eventHash, bytes32 auditHash, address indexed actor);
    event BatchRecalled(bytes32 indexed batchId, string reason);
    event RecallCleared(bytes32 indexed batchId);

    modifier onlyOwner() { require(msg.sender == owner, "not owner"); _; }
    modifier onlyRegistrar() { require(registrars[msg.sender] || msg.sender == owner, "not registrar"); _; }

    constructor() { owner = msg.sender; registrars[msg.sender] = true; }

    function setRegistrar(address account, bool enabled) external onlyOwner {
        require(account != address(0), "zero address");
        registrars[account] = enabled;
        emit RegistrarUpdated(account, enabled);
    }

    function transferOwnership(address newOwner) external onlyOwner {
        require(newOwner != address(0), "zero address");
        pendingOwner = newOwner;
    }
    function acceptOwnership() external {
        require(msg.sender == pendingOwner, "not pending owner");
        emit OwnershipTransferred(owner, pendingOwner);
        owner = pendingOwner; pendingOwner = address(0);
        registrars[owner] = true;
    }

    function registerBatch(bytes32 batchId, bytes32 productHash, uint64 manufacturedAt) external onlyRegistrar {
        require(batchId != bytes32(0), "zero batch id");
        require(!batches[batchId].exists, "batch exists");
        require(productHash != bytes32(0), "empty product hash");
        require(manufacturedAt != 0 && manufacturedAt <= block.timestamp, "bad manufacturedAt");
        batches[batchId] = Batch(productHash, msg.sender, manufacturedAt, false, true);
        emit BatchRegistered(batchId, productHash, msg.sender);
    }

    /// @notice Anchor one custody event + the off-chain audit-log head hash.
    function anchorCustody(bytes32 batchId, bytes32 eventHash, bytes32 auditHash_) external onlyRegistrar {
        require(batches[batchId].exists, "unknown batch");
        require(!batches[batchId].recalled, "batch recalled");
        require(eventHash != bytes32(0) && auditHash_ != bytes32(0), "empty hash");
        auditHead[batchId] = auditHash_;
        custodyCount[batchId] += 1;
        emit CustodyAnchored(batchId, eventHash, auditHash_, msg.sender);
    }

    function recallBatch(bytes32 batchId, string calldata reason) external onlyRegistrar {
        require(batches[batchId].exists, "unknown batch");
        require(!batches[batchId].recalled, "already recalled");
        require(bytes(reason).length > 0, "reason required");
        batches[batchId].recalled = true;
        emit BatchRecalled(batchId, reason);
    }

    function clearRecall(bytes32 batchId) external onlyOwner {
        require(batches[batchId].exists, "unknown batch");
        require(batches[batchId].recalled, "not recalled");
        batches[batchId].recalled = false;
        emit RecallCleared(batchId);
    }

    function isRecalled(bytes32 batchId) external view returns (bool) {
        return batches[batchId].exists && batches[batchId].recalled;
    }
}
