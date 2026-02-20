"""
Example script to query the Neo4j graph for fraud detection.

This script uses the Neo4jClient to run various queries and prints the results.
"""

from neo4j_client import Neo4jClient

def main():
    """
    Main function to connect to Neo4j, run queries, and print results.
    """
    print("Connecting to Neo4j...")
    client = Neo4jClient()

    if not client.verify_connectivity():
        print("Could not connect to Neo4j. Please ensure the database is running.")
        return

    print("Connected to Neo4j successfully.")
    print() # for a newline

    # --- Find and print potential fraud rings ---
    print("--- Finding potential fraud rings (users who paid the same payees) ---")
    fraud_rings = client.find_fraud_rings(min_users=3)
    if fraud_rings:
        for i, ring in enumerate(fraud_rings, 1):
            print(f"  Ring {i}:")
            print(f"    - Ring Size: {ring['ringSize']} users")
            print(f"    - Users: {', '.join(ring['users'])}")
            print(f"    - Common Payees: {', '.join(ring['payees'])}")
    else:
        print("  No significant fraud rings found.")
    print("-" * 50)

    # --- Find and print potential mule accounts ---
    print("\n--- Finding potential mule accounts (payees receiving from many users) ---")
    mule_accounts = client.find_mule_accounts(min_senders=5)
    if mule_accounts:
        for i, mule in enumerate(mule_accounts, 1):
            print(f"  Mule Account {i}:")
            print(f"    - VPA: {mule['vpaId']}")
            print(f"    - Sender Count: {mule['senderCount']}")
    else:
        print("  No significant mule accounts found.")
    print("-" * 50)

    # --- Find and print shared devices ---
    print("\n--- Finding devices shared by multiple users ---")
    shared_devices = client.find_shared_devices(min_users=2)
    if shared_devices:
        for i, device in enumerate(shared_devices, 1):
            print(f"  Shared Device {i}:")
            print(f"    - Device ID: {device['deviceId']}")
            print(f"    - User Count: {device['userCount']}")
            print(f"    - Users: {', '.join(map(str, device['users']))}")
    else:
        print("  No shared devices found.")
    print("-" * 50)

    # --- Get graph for a specific user (optional) ---
    # You can uncomment this section and provide a valid user ID to test it.
    # print("\n--- Getting graph for a specific user ---")
    #
    # # Get a user ID from the database to test with.
    # # This is a placeholder, you should replace it with a real user ID from your data.
    # sample_user_id = "some_user_id" 
    # user_graph = client.get_user_graph(sample_user_id)
    #
    # if user_graph and (user_graph['nodes'] or user_graph['relationships']):
    #     print(f"  Found {len(user_graph['nodes'])} nodes and {len(user_graph['relationships'])} relationships for user {sample_user_id}")
    # else:
    #     print(f"  Could not find graph data for user {sample_user_id}")
    # print("-" * 50)


if __name__ == "__main__":
    main()