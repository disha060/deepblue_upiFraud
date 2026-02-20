"""
Sync Data from MongoDB to Neo4j

This module syncs transaction data from MongoDB to Neo4j to build
the graph database for fraud detection.

Features:
- Sync users, devices, payees, and transactions
- Incremental sync for new transactions
- Handle large datasets efficiently
- Error handling and logging
"""

import os
import sys
from pathlib import Path
from datetime import datetime
import logging

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# MongoDB connection - Use Atlas cloud DB
MONGODB_URI = os.getenv("MONGODB_URI", "mongodb+srv://disha:abcd1234@cluster0.4fhftgq.mongodb.net/UpiFraudDeepBlue")
MONGODB_DB = os.getenv("MONGODB_DB", "UpiFraudDeepBlue")


def get_mongo_collection(collection_name: str):
    """Get MongoDB collection."""
    try:
        from pymongo import MongoClient
        client = MongoClient(MONGODB_URI, serverSelectionTimeoutMS=2000)
        # Try to get the collection to verify connection
        db = client[MONGODB_DB]
        # Verify the connection by accessing the collection
        collection = db[collection_name]
        # Try a simple operation to verify connection works
        client.server_info()
        return collection
    except Exception as e:
        logger.error(f"Failed to connect to MongoDB: {e}")
        return None


def sync_users(neo4j_client, batch_size: int = 100):
    """
    Sync users from MongoDB to Neo4j.
    
    Args:
        neo4j_client: Neo4j client
        batch_size: Number of users to process at a time
    """
    users_collection = get_mongo_collection("users")
    if users_collection is None:
        logger.error("Cannot sync users - MongoDB not available")
        return 0
    
    synced = 0
    try:
        # Fetch users and ensure we get the _id field
        users = users_collection.find({}, {"email": 1, "username": 1, "role": 1})
        
        for user in users:
            user_id = str(user["_id"])
            
            properties = {
                "email": user.get("email"),
                "username": user.get("username"),
                "role": user.get("role", "user"),
                "syncedAt": datetime.now().isoformat()
            }
            
            neo4j_client.create_user_node(user_id, properties)
            synced += 1
            
            if synced % batch_size == 0:
                logger.info(f"Synced {synced} users...")
        
        logger.info(f"Synced {synced} users to Neo4j")
        
    except Exception as e:
        logger.error(f"Error syncing users: {e}")
    
    return synced


def sync_devices(neo4j_client, batch_size: int = 100):
    """
    Sync devices from MongoDB to Neo4j.
    
    Args:
        neo4j_client: Neo4j client
        batch_size: Number of devices to process at a time
    """
    users_collection = get_mongo_collection("users")
    if users_collection is None:
        logger.error("Cannot sync devices - MongoDB not available")
        return 0
    
    synced = 0
    try:
        users = users_collection.find({"devices": {"$exists": True, "$ne": []}})
        
        for user in users:
            user_id = user.get("userId") or str(user.get("_id"))
            devices = user.get("devices", [])
            
            for device in devices:
                device_id = device.get("deviceId")
                if not device_id:
                    continue
                
                # Create device node
                properties = {
                    "name": device.get("name"),
                    "type": device.get("type"),
                    "os": device.get("os"),
                    "browser": device.get("browser"),
                    "userAgent": device.get("userAgent"),
                    "syncedAt": datetime.now().isoformat()
                }
                neo4j_client.create_device_node(device_id, properties)
                
                # Create relationship
                neo4j_client.create_device_relationship(user_id, device_id)
                synced += 1
        
        logger.info(f"Synced {synced} device relationships to Neo4j")
        
    except Exception as e:
        logger.error(f"Error syncing devices: {e}")
    
    return synced


def sync_payees(neo4j_client, batch_size: int = 100):
    """
    Sync payees from MongoDB to Neo4j.
    
    Args:
        neo4j_client: Neo4j client
        batch_size: Number of payees to process at a time
    """
    # Payees are stored in transactions, so we extract unique ones
    transactions_collection = get_mongo_collection("transactions")
    if transactions_collection is None:
        logger.error("Cannot sync payees - MongoDB not available")
        return 0
    
    synced = 0
    try:
        # Get unique payees from transactions
        pipeline = [
            {"$match": {"recipientVPA": {"$exists": True}}},
            {"$group": {"_id": "$recipientVPA", "name": {"$first": "$recipientName"}}},
            {"$limit": 5000}
        ]
        
        payees = list(transactions_collection.aggregate(pipeline))
        
        for payee in payees:
            vpa_id = payee["_id"]
            properties = {
                "name": payee.get("name"),
                "syncedAt": datetime.now().isoformat()
            }
            neo4j_client.create_payee_node(vpa_id, properties)
            synced += 1
            
            if synced % batch_size == 0:
                logger.info(f"Synced {synced} payees...")
        
        logger.info(f"Synced {synced} payees to Neo4j")
        
    except Exception as e:
        logger.error(f"Error syncing payees: {e}")
    
    return synced


def sync_transactions(neo4j_client, batch_size: int = 100):
    """
    Sync transactions from MongoDB to Neo4j.
    
    Args:
        neo4j_client: Neo4j client
        batch_size: Number of transactions to process at a time
    """
    transactions_collection = get_mongo_collection("transactions")
    if transactions_collection is None:
        logger.error("Cannot sync transactions - MongoDB not available")
        return 0
    
    synced = 0
    try:
        transactions = transactions_collection.find({
            "status": {"$in": ["completed", "pending"]}
        }).sort("createdAt", -1).limit(10000)
        
        for tx in transactions:
            from_user_id = str(tx.get("userId")) # Convert ObjectId to string
            to_vpa_id = tx.get("recipientVPA")
            tx_id = tx.get("transactionId") or str(tx.get("_id"))
            
            if not from_user_id or not to_vpa_id:
                continue
            
            properties = {
                "amount": tx.get("amount", 0),
                "timestamp": tx.get("timestamp") or tx.get("createdAt"),
                "status": tx.get("status"),
                "syncedAt": datetime.now().isoformat()
            }
            
            neo4j_client.create_transaction_relationship(
                from_user_id, 
                to_vpa_id, 
                tx_id, 
                properties
            )
            synced += 1
            
            if synced % batch_size == 0:
                logger.info(f"Synced {synced} transactions...")
        
        logger.info(f"Synced {synced} transactions to Neo4j")
        
    except Exception as e:
        logger.error(f"Error syncing transactions: {e}")
    
    return synced


def sync_locations(neo4j_client, batch_size: int = 100):
    """
    Sync locations from MongoDB to Neo4j.
    
    Args:
        neo4j_client: Neo4j client
        batch_size: Number of locations to process at a time
    """
    transactions_collection = get_mongo_collection("transactions")
    if transactions_collection is None:
        logger.error("Cannot sync locations - MongoDB not available")
        return 0
    
    synced = 0
    try:
        # Get unique locations from transactions
        pipeline = [
            {"$match": {"location": {"$exists": True}}},
            {"$group": {
                "_id": "$location.city",
                "state": {"$first": "$location.state"},
                "latitude": {"$first": "$location.latitude"},
                "longitude": {"$first": "$location.longitude"}
            }},
            {"$match": {"_id": {"$ne": None}}},
            {"$limit": 1000}
        ]
        
        locations = list(transactions_collection.aggregate(pipeline))
        
        for loc in locations:
            location_id = loc["_id"]
            properties = {
                "city": loc.get("_id"),
                "state": loc.get("state"),
                "latitude": loc.get("latitude"),
                "longitude": loc.get("longitude"),
                "syncedAt": datetime.now().isoformat()
            }
            neo4j_client.create_location_node(location_id, properties)
            synced += 1
        
        logger.info(f"Synced {synced} locations to Neo4j")
        
    except Exception as e:
        logger.error(f"Error syncing locations: {e}")
    
    return synced


def full_sync(neo4j_client):
    """
    Perform a full sync from MongoDB to Neo4j.
    
    Args:
        neo4j_client: Neo4j client
    
    Returns:
        Dictionary with sync results
    """
    logger.info("Starting full sync from MongoDB to Neo4j...")
    
    results = {
        "users": 0,
        "devices": 0,
        "payees": 0,
        "transactions": 0,
        "locations": 0
    }
    
    # Step 1: Sync users
    logger.info("Syncing users...")
    results["users"] = sync_users(neo4j_client)
    
    # Step 2: Sync devices
    logger.info("Syncing devices...")
    results["devices"] = sync_devices(neo4j_client)
    
    # Step 3: Sync payees
    logger.info("Syncing payees...")
    results["payees"] = sync_payees(neo4j_client)
    
    # Step 4: Sync transactions
    logger.info("Syncing transactions...")
    results["transactions"] = sync_transactions(neo4j_client)
    
    # Step 5: Sync locations
    logger.info("Syncing locations...")
    results["locations"] = sync_locations(neo4j_client)
    
    # Get Neo4j stats
    stats = neo4j_client.get_stats()
    results["neo4j_stats"] = stats
    
    logger.info("Full sync complete!")
    logger.info(f"Results: {results}")
    
    return results


def incremental_sync(neo4j_client, since: datetime = None):
    """
    Perform incremental sync for new transactions only.
    
    Args:
        neo4j_client: Neo4j client
        since: Sync transactions after this time (default: last hour)
    
    Returns:
        Number of transactions synced
    """
    if since is None:
        since = datetime.now() - timedelta(hours=1)
    
    logger.info(f"Starting incremental sync since {since}...")
    
    transactions_collection = get_mongo_collection("transactions")
    if transactions_collection is None:
        logger.error("Cannot sync - MongoDB not available")
        return 0
    
    try:
        transactions = transactions_collection.find({
            "createdAt": {"$gte": since}
        })
        
        synced = 0
        for tx in transactions:
            from_user_id = str(tx.get("userId"))
            to_vpa_id = tx.get("recipientVPA")
            tx_id = tx.get("transactionId") or str(tx.get("_id"))
            
            if not from_user_id or not to_vpa_id:
                continue
            
            properties = {
                "amount": tx.get("amount", 0),
                "timestamp": tx.get("timestamp") or tx.get("createdAt"),
                "status": tx.get("status"),
                "syncedAt": datetime.now().isoformat()
            }
            
            neo4j_client.create_transaction_relationship(
                from_user_id, 
                to_vpa_id, 
                tx_id, 
                properties
            )
            synced += 1
        
        logger.info(f"Incremental sync complete: {synced} transactions")
        return synced
        
    except Exception as e:
        logger.error(f"Error in incremental sync: {e}")
        return 0


if __name__ == "__main__":
    from neo4j_client import Neo4jClient
    from datetime import timedelta
    
    # Connect to Neo4j
    client = Neo4jClient()
    
    if client.verify_connectivity():
        print("Connected to Neo4j")
        
        # Check if MongoDB is available
        test_collection = get_mongo_collection("users")
        if test_collection is not None:
            print("Connected to MongoDB")
            
            # Run full sync
            results = full_sync(client)
            print(f"\nSync Results:")
            for key, value in results.items():
                print(f"  {key}: {value}")
        else:
            print("MongoDB not available")
    else:
        print("Neo4j not available")
        print("\nTo run this script:")
        print("1. Start Neo4j: docker run -p 7474:7474 -p 7687:7687 -e NEO4J_AUTH=neo4j/password neo4j")
        print("2. Ensure MongoDB is running")
        print("3. Run: python sync_from_mongodb.py")
