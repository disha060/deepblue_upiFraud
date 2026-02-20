"""
Simple Neo4j Graph Visualization Script
Run this to see a text-based view of the graph
"""
from neo4j_client import Neo4jClient

def view_graph():
    client = Neo4jClient()
    
    print("\n" + "="*60)
    print("NEO4J GRAPH VIEWER")
    print("="*60)
    
    # Get database statistics using get_stats()
    print("\n📊 DATABASE STATS:")
    stats = client.get_stats()
    for key, value in stats.items():
        print(f"  {key}: {value}")
    
    # Get fraud rings using find_fraud_rings()
    print("\n🔍 POTENTIAL FRAUD RINGS:")
    fraud_rings = client.find_fraud_rings(min_users=2)
    if fraud_rings:
        for i, ring in enumerate(fraud_rings[:5]):
            print(f"  Ring {i+1}:")
            print(f"    Users: {ring['users']}")
            print(f"    Payees: {ring['payees']}")
            print(f"    Ring Size: {ring['ringSize']}")
    else:
        print("  No fraud rings detected")
    
    # Get mule accounts using find_mule_accounts()
    print("\n🚨 POTENTIAL MULE ACCOUNTS:")
    mule_accounts = client.find_mule_accounts(min_senders=3)
    if mule_accounts:
        for mule in mule_accounts[:5]:
            print(f"  VPA: {mule['vpaId']}, Senders: {mule['senderCount']}")
    else:
        print("  No mule accounts detected")
    
    # Get shared devices using find_shared_devices()
    print("\n⚠️ SHARED DEVICES (Potential Fraud):")
    shared_devices = client.find_shared_devices(min_users=2)
    if shared_devices:
        for sd in shared_devices[:5]:
            print(f"  Device: {sd['deviceId']}")
            print(f"    Users: {sd['users']}")
            print(f"    Count: {sd['userCount']}")
    else:
        print("  No shared devices detected")
    
    print("\n" + "="*60)
    print("NEO4J BROWSER QUERIES (Copy these to http://localhost:7474)")
    print("="*60)
    print("""
1. View all nodes:
   MATCH (n) RETURN n LIMIT 25

2. View users and payees:
   MATCH (u:User)-[r:PAID_TO]->(p:Payee) 
   RETURN u, p, r LIMIT 25

3. View fraud rings (users who used same device):
   MATCH path = (u1:User)-[:USES_DEVICE]->(d:Device)<-[:USES_DEVICE]-(u2:User)
   RETURN path LIMIT 10

4. View transactions:
   MATCH (u:User)-[r:PAID_TO]->(p:Payee)
   RETURN u.userId, p.vpaId, r.amount LIMIT 25

5. View devices:
   MATCH (d:Device)<-[:USES_DEVICE]-(u:User)
   RETURN d.deviceId, collect(u.userId) as users LIMIT 10
""")
    print("="*60 + "\n")

if __name__ == "__main__":
    view_graph()
