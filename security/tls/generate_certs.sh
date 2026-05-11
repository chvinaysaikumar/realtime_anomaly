#!/bin/bash

# =============================================================================
# TLS/SSL Certificate Generation Script
# Real-Time Network Traffic Anomaly Detection System
# =============================================================================
# This script generates self-signed certificates for development/testing
# For production, use certificates from a trusted Certificate Authority (CA)
# =============================================================================

set -e  # Exit on any error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration
CERT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VALIDITY_DAYS=365
KEY_SIZE=4096
COUNTRY="IN"
STATE="Delhi"
CITY="New Delhi"
ORGANIZATION="Anomaly Detection System"
ORGANIZATIONAL_UNIT="Security"
COMMON_NAME="anomaly-detection.local"
EMAIL="admin@anomaly-detection.local"

echo -e "${BLUE}==============================================================================${NC}"
echo -e "${BLUE}TLS/SSL Certificate Generation for Real-Time Anomaly Detection System${NC}"
echo -e "${BLUE}==============================================================================${NC}"
echo ""

# Function to print colored messages
print_info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

print_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Check if OpenSSL is installed
if ! command -v openssl &> /dev/null; then
    print_error "OpenSSL is not installed. Please install it first."
    exit 1
fi

print_success "OpenSSL found: $(openssl version)"
echo ""

# Create directory if it doesn't exist
mkdir -p "$CERT_DIR"
cd "$CERT_DIR"

print_info "Certificate directory: $CERT_DIR"
print_info "Validity period: $VALIDITY_DAYS days"
print_info "Key size: $KEY_SIZE bits"
echo ""

# Check if certificates already exist
if [ -f "ca.crt" ] || [ -f "server.crt" ] || [ -f "client.crt" ]; then
    print_warning "Existing certificates found!"
    read -p "Do you want to overwrite them? (yes/no): " -r
    echo ""
    if [[ ! $REPLY =~ ^[Yy]es$ ]]; then
        print_info "Certificate generation cancelled."
        exit 0
    fi
    print_info "Removing existing certificates..."
    rm -f ca.* server.* client.* *.pem *.srl
fi

# =============================================================================
# Step 1: Generate CA (Certificate Authority)
# =============================================================================
print_info "Step 1/5: Generating Certificate Authority (CA)..."

# Generate CA private key
openssl genrsa -out ca.key $KEY_SIZE 2>/dev/null

# Generate CA certificate
openssl req -new -x509 -days $VALIDITY_DAYS -key ca.key -out ca.crt \
    -subj "/C=$COUNTRY/ST=$STATE/L=$CITY/O=$ORGANIZATION/OU=$ORGANIZATIONAL_UNIT CA/CN=CA $COMMON_NAME/emailAddress=$EMAIL" \
    2>/dev/null

print_success "CA certificate generated: ca.crt"
print_success "CA private key generated: ca.key"
echo ""

# =============================================================================
# Step 2: Generate Server Certificate
# =============================================================================
print_info "Step 2/5: Generating Server Certificate..."

# Generate server private key
openssl genrsa -out server.key $KEY_SIZE 2>/dev/null

# Generate server certificate signing request (CSR)
openssl req -new -key server.key -out server.csr \
    -subj "/C=$COUNTRY/ST=$STATE/L=$CITY/O=$ORGANIZATION/OU=$ORGANIZATIONAL_UNIT Server/CN=$COMMON_NAME/emailAddress=$EMAIL" \
    2>/dev/null

# Create server extensions file
cat > server_ext.cnf <<EOF
basicConstraints = CA:FALSE
nsCertType = server
nsComment = "OpenSSL Generated Server Certificate"
subjectKeyIdentifier = hash
authorityKeyIdentifier = keyid,issuer:always
keyUsage = critical, digitalSignature, keyEncipherment
extendedKeyUsage = serverAuth
subjectAltName = @alt_names

[alt_names]
DNS.1 = localhost
DNS.2 = $COMMON_NAME
DNS.3 = *.${COMMON_NAME}
IP.1 = 127.0.0.1
IP.2 = 0.0.0.0
EOF

# Sign server certificate with CA
openssl x509 -req -in server.csr -CA ca.crt -CAkey ca.key \
    -CAcreateserial -out server.crt -days $VALIDITY_DAYS \
    -extfile server_ext.cnf 2>/dev/null

print_success "Server certificate generated: server.crt"
print_success "Server private key generated: server.key"
echo ""

# =============================================================================
# Step 3: Generate Client Certificate
# =============================================================================
print_info "Step 3/5: Generating Client Certificate..."

# Generate client private key
openssl genrsa -out client.key $KEY_SIZE 2>/dev/null

# Generate client certificate signing request (CSR)
openssl req -new -key client.key -out client.csr \
    -subj "/C=$COUNTRY/ST=$STATE/L=$CITY/O=$ORGANIZATION/OU=$ORGANIZATIONAL_UNIT Client/CN=client.$COMMON_NAME/emailAddress=$EMAIL" \
    2>/dev/null

# Create client extensions file
cat > client_ext.cnf <<EOF
basicConstraints = CA:FALSE
nsCertType = client, email
nsComment = "OpenSSL Generated Client Certificate"
subjectKeyIdentifier = hash
authorityKeyIdentifier = keyid,issuer
keyUsage = critical, nonRepudiation, digitalSignature, keyEncipherment
extendedKeyUsage = clientAuth, emailProtection
EOF

# Sign client certificate with CA
openssl x509 -req -in client.csr -CA ca.crt -CAkey ca.key \
    -CAcreateserial -out client.crt -days $VALIDITY_DAYS \
    -extfile client_ext.cnf 2>/dev/null

print_success "Client certificate generated: client.crt"
print_success "Client private key generated: client.key"
echo ""

# =============================================================================
# Step 4: Generate DH Parameters for Perfect Forward Secrecy
# =============================================================================
print_info "Step 4/5: Generating Diffie-Hellman parameters (this may take a while)..."

openssl dhparam -out dhparam.pem 2048 2>/dev/null

print_success "DH parameters generated: dhparam.pem"
echo ""

# =============================================================================
# Step 5: Create PEM bundles and verify certificates
# =============================================================================
print_info "Step 5/5: Creating PEM bundles and verifying certificates..."

# Create server PEM bundle (cert + key)
cat server.crt server.key > server.pem
print_success "Server PEM bundle created: server.pem"

# Create client PEM bundle (cert + key)
cat client.crt client.key > client.pem
print_success "Client PEM bundle created: client.pem"

# Verify server certificate
if openssl verify -CAfile ca.crt server.crt 2>/dev/null | grep -q "OK"; then
    print_success "Server certificate verified successfully"
else
    print_error "Server certificate verification failed"
    exit 1
fi

# Verify client certificate
if openssl verify -CAfile ca.crt client.crt 2>/dev/null | grep -q "OK"; then
    print_success "Client certificate verified successfully"
else
    print_error "Client certificate verification failed"
    exit 1
fi

echo ""

# =============================================================================
# Cleanup temporary files
# =============================================================================
print_info "Cleaning up temporary files..."
rm -f *.csr *.srl *_ext.cnf

# =============================================================================
# Set appropriate permissions
# =============================================================================
print_info "Setting file permissions..."
chmod 600 *.key *.pem
chmod 644 *.crt dhparam.pem

# =============================================================================
# Display certificate information
# =============================================================================
echo ""
echo -e "${BLUE}==============================================================================${NC}"
echo -e "${GREEN}Certificate Generation Complete!${NC}"
echo -e "${BLUE}==============================================================================${NC}"
echo ""
print_info "Generated files:"
echo "  - ca.crt            : Certificate Authority certificate"
echo "  - ca.key            : Certificate Authority private key"
echo "  - server.crt        : Server certificate"
echo "  - server.key        : Server private key"
echo "  - server.pem        : Server certificate + key bundle"
echo "  - client.crt        : Client certificate"
echo "  - client.key        : Client private key"
echo "  - client.pem        : Client certificate + key bundle"
echo "  - dhparam.pem       : Diffie-Hellman parameters"
echo ""

# Display certificate details
print_info "CA Certificate Details:"
openssl x509 -in ca.crt -noout -subject -issuer -dates -fingerprint
echo ""

print_info "Server Certificate Details:"
openssl x509 -in server.crt -noout -subject -issuer -dates -fingerprint
echo ""

print_info "Client Certificate Details:"
openssl x509 -in client.crt -noout -subject -issuer -dates -fingerprint
echo ""

# Security warnings
print_warning "IMPORTANT SECURITY NOTES:"
echo "  1. These are self-signed certificates for development/testing only"
echo "  2. For production, use certificates from a trusted Certificate Authority"
echo "  3. Keep private keys (*.key, *.pem) secure and never commit to version control"
echo "  4. Add *.key and *.pem to your .gitignore file"
echo "  5. Certificates are valid for $VALIDITY_DAYS days"
echo ""

# Create .gitignore if it doesn't exist
if [ ! -f ".gitignore" ]; then
    cat > .gitignore <<EOF
# Private keys and sensitive files
*.key
*.pem
ca.key
server.key
client.key

# Certificate signing requests
*.csr

# Serial numbers
*.srl

# Extension config files
*_ext.cnf
EOF
    print_success ".gitignore file created"
fi

echo ""
echo -e "${GREEN}==============================================================================${NC}"
echo -e "${GREEN}Setup Complete! You can now enable TLS in your .env file:${NC}"
echo -e "${GREEN}==============================================================================${NC}"
echo ""
echo "  TLS_ENABLED=true"
echo "  TLS_CERT_FILE=security/tls/server.crt"
echo "  TLS_KEY_FILE=security/tls/server.key"
echo "  TLS_CA_FILE=security/tls/ca.crt"
echo ""
print_success "Certificate generation completed successfully!"
echo ""


