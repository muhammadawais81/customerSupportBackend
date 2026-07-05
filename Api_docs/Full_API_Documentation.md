# Customer Support Backend API Documentation

This document explains all the API endpoints for the Customer Support Backend, ready to use with your Next.js frontend!

---

## Authentication
All **admin-only** endpoints and **chat endpoints** require a Bearer token in the Authorization header.
- **How to get a token**: Use the login API first
- **Header format**: `Authorization: Bearer <your_access_token>`

---

---

## 🔑 Auth & User Endpoints

---

__________________________________
🌐Api #1: Register a new user
📌route: /api/register
👉methode: POST

👉Query Parameter: None
👉Query URL: None
👉api body: (Template)
______________________
{
  "first_name": "John",
  "last_name": "Doe",
  "organization": "Acme Corp",
  "email": "john@example.com",
  "password": "securePassword123"
}
_____________________________
👉Api output: (Template)
_____________________________
{
  "id": 1,
  "first_name": "John",
  "last_name": "Doe",
  "organization": "Acme Corp",
  "email": "john@example.com",
  "role": "admin",
  "is_verified": false,
  "must_reset_password": false,
  "created_at": "2026-06-27T22:00:00Z",
  "updated_at": null
}
_____________________________
**Important**: First user to register will automatically get the **admin** role!

---

__________________________________
🌐Api #2: User Login
📌route: /api/login
👉methode: POST
👉Query Parameter: None
👉Query URL: None
👉api body: (Template)
______________________
{
  "email": "john@example.com",
  "password": "securePassword123"
}
_____________________________
👉Api output: (Template)
_____________________________
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer",
  "refresh_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
}
_____________________________

---

__________________________________
🌐Api #3: Verify Email
📌route: /api/verify-email
👉methode: POST
👉Query Parameter: None
👉Query URL: None
👉api body: (Template)
______________________
{
  "email": "john@example.com",
  "code": "123456"
}
_____________________________
👉Api output: (Template)
_____________________________
{
  "message": "Email verified successfully"
}
_____________________________

---

__________________________________
🌐Api #4: Refresh Token
📌route: /api/refresh-token
👉methode: POST
👉Query Parameter: None
👉Query URL: None
👉api body: (Template)
______________________
{
  "refresh_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
}
_____________________________
👉Api output: (Template)
_____________________________
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer",
  "refresh_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
}
_____________________________

---

__________________________________
🌐Api #5: Get Current User
📌route: /api/me
👉methode: GET
👉Query Parameter: None
👉Query URL: None
👉api body: None
👉Requires Bearer Token: YES
👉Api output: (Template)
_____________________________
{
  "id": 1,
  "first_name": "John",
  "last_name": "Doe",
  "organization": "Acme Corp",
  "email": "john@example.com",
  "role": "admin",
  "is_verified": true,
  "must_reset_password": false,
  "created_at": "2026-06-27T22:00:00Z",
  "updated_at": null
}
_____________________________

---

__________________________________
🌐Api #6: Forgot Password
📌route: /api/forgot-password
👉methode: POST
👉Query Parameter: None
👉Query URL: None
👉api body: (Template)
______________________
{
  "email": "john@example.com"
}
_____________________________
👉Api output: (Template)
_____________________________
{
  "message": "If the email exists, a reset code has been sent"
}
_____________________________

---

__________________________________
🌐Api #7: Reset Password
📌route: /api/reset-password
👉methode: POST
👉Query Parameter: None
👉Query URL: None
👉api body: (Template)
______________________
{
  "email": "john@example.com",
  "code": "123456",
  "new_password": "newSecurePassword456"
}
_____________________________
👉Api output: (Template)
_____________________________
{
  "message": "Password reset successfully"
}
_____________________________

---

---

## 📄 Admin Document Management Endpoints
**All these endpoints require Bearer token AND admin role!**

---

__________________________________
🌐Api #8: Upload Documents (Admin Only)
📌route: /api/admin/documents/upload
👉methode: POST
👉Query Parameter: None
👉Query URL: None
👉Requires Bearer Token: YES
👉Requires Admin Role: YES
👉api body: (Form-Data, NOT JSON!)
Fields: "files" (multiple files allowed)
Supported file types: .pdf, .docx, .txt, .csv, .md
Max file size: 25 MB
👉Api output: (Template)
_____________________________
{
  "success": true,
  "message": "Documents uploaded successfully",
  "data": {
    "documents": [
      {
        "id": 1,
        "filename": "FAQ.pdf",
        "status": "UPLOADED"
      },
      {
        "id": 2,
        "filename": "Pricing.docx",
        "status": "UPLOADED"
      }
    ]
  }
}
_____________________________

---

__________________________________
🌐Api #9: Get All Documents (Admin Only)
📌route: /api/admin/documents
👉methode: GET
👉Query Parameter: None
👉Query URL: None
👉Requires Bearer Token: YES
👉Requires Admin Role: YES
👉api body: None
👉Api output: (Template)
_____________________________
{
  "success": true,
  "message": "Documents retrieved successfully",
  "data": {
    "documents": [
      {
        "id": 1,
        "company_id": 1,
        "original_filename": "FAQ.pdf",
        "stored_filename": "a1b2c3d4e5f6.pdf",
        "file_size": 1024000,
        "file_type": "pdf",
        "storage_path": "uploads/1/a1b2c3d4e5f6.pdf",
        "status": "COMPLETED",
        "created_at": "2026-06-27T22:00:00Z",
        "updated_at": "2026-06-27T22:01:00Z"
      },
      {
        "id": 2,
        "company_id": 1,
        "original_filename": "Pricing.docx",
        "stored_filename": "f6e5d4c3b2a1.docx",
        "file_size": 512000,
        "file_type": "docx",
        "storage_path": "uploads/1/f6e5d4c3b2a1.docx",
        "status": "PROCESSING",
        "created_at": "2026-06-27T22:00:30Z",
        "updated_at": null
      }
    ]
  }
}
_____________________________
**Document Statuses**:
- UPLOADED: Just uploaded, not processed yet
- PROCESSING: Currently being processed (text extraction → chunking → embedding → Pinecone)
- COMPLETED: Processing done, ready for use
- FAILED: Processing failed

---

__________________________________
🌐Api #10: Get Single Document (Admin Only)
📌route: /api/admin/documents/{document_id}
👉methode: GET
👉Query Parameter: None
👉Query URL: /api/admin/documents/1
👉Requires Bearer Token: YES
👉Requires Admin Role: YES
👉api body: None
👉Api output: (Template)
_____________________________
{
  "success": true,
  "message": "Document retrieved successfully",
  "data": {
    "document": {
      "id": 1,
      "company_id": 1,
      "original_filename": "FAQ.pdf",
      "stored_filename": "a1b2c3d4e5f6.pdf",
      "file_size": 1024000,
      "file_type": "pdf",
      "storage_path": "uploads/1/a1b2c3d4e5f6.pdf",
      "status": "COMPLETED",
      "created_at": "2026-06-27T22:00:00Z",
      "updated_at": "2026-06-27T22:01:00Z"
    }
  }
}
_____________________________

---

__________________________________
🌐Api #11: Delete Document (Admin Only)
📌route: /api/admin/documents/{document_id}
👉methode: DELETE
👉Query Parameter: None
👉Query URL: /api/admin/documents/1
👉Requires Bearer Token: YES
👉Requires Admin Role: YES
👉api body: None
👉Api output: (Template)
_____________________________
{
  "success": true,
  "message": "Document deleted successfully"
}
_____________________________
**What gets deleted**:
- File from local storage
- Document record in PostgreSQL
- All vectors for that document in Pinecone

---

__________________________________
🌐Api #12: Reprocess Document (Admin Only)
📌route: /api/admin/documents/{document_id}/reprocess
👉methode: POST
👉Query Parameter: None
👉Query URL: /api/admin/documents/1/reprocess
👉Requires Bearer Token: YES
👉Requires Admin Role: YES
👉api body: None
👉Api output: (Template)
_____________________________
{
  "success": true,
  "message": "Document reprocessing started",
  "data": {
    "document": {
      "id": 1,
      "company_id": 1,
      "original_filename": "FAQ.pdf",
      "stored_filename": "a1b2c3d4e5f6.pdf",
      "file_size": 1024000,
      "file_type": "pdf",
      "storage_path": "uploads/1/a1b2c3d4e5f6.pdf",
      "status": "PROCESSING",
      "created_at": "2026-06-27T22:00:00Z",
      "updated_at": "2026-06-27T22:02:00Z"
    }
  }
}
_____________________________

---

---

## Next.js Integration Tips
Here are some quick tips for integrating these APIs into your Next.js app:

1. **Use fetch or axios for API calls**:
   ```javascript
   // Example login call
   const login = async (email, password) => {
     const res = await fetch("http://localhost:8000/api/login", {
       method: "POST",
       headers: { "Content-Type": "application/json" },
       body: JSON.stringify({ email, password }),
     });
     return await res.json();
   };
   ```

2. **Store access token securely**: Use `localStorage` (for SPA) or `cookies` (for SSR/SSG)
3. **Upload files with FormData**: For the upload documents endpoint
4. **Handle errors gracefully**: Check the `success` field in admin responses

---

---

## 💬 Chat with AI Agent Endpoints
**All these endpoints require a Bearer token!**

---

__________________________________
🌐Api #13: Create New Chat
📌route: /api/chats
👉methode: POST
👉Query Parameter: None
👉Query URL: None
👉Requires Bearer Token: YES
👉api body: (Template)
______________________
{
  "title": "New Conversation"
}
_____________________________
👉Api output: (Template)
_____________________________
{
  "success": true,
  "message": "Chat created successfully",
  "data": {
    "chat": {
      "id": 1,
      "user_id": 1,
      "company_id": 1,
      "title": "New Conversation",
      "created_at": "2026-06-27T22:00:00Z",
      "updated_at": null,
      "messages": null
    }
  }
}
_____________________________

---

__________________________________
🌐Api #14: Get All User Chats
📌route: /api/chats
👉methode: GET
👉Query Parameter: None
👉Query URL: None
👉Requires Bearer Token: YES
👉api body: None
👉Api output: (Template)
_____________________________
{
  "success": true,
  "message": "Chats retrieved successfully",
  "data": {
    "chats": [
      {
        "id": 1,
        "user_id": 1,
        "company_id": 1,
        "title": "New Conversation",
        "created_at": "2026-06-27T22:00:00Z",
        "updated_at": null,
        "messages": null
      }
    ]
  }
}
_____________________________

---

__________________________________
🌐Api #15: Get Single Chat (with Messages)
📌route: /api/chats/{chat_id}
👉methode: GET
👉Query Parameter: None
👉Query URL: /api/chats/1
👉Requires Bearer Token: YES
👉api body: None
👉Api output: (Template)
_____________________________
{
  "success": true,
  "message": "Chat retrieved successfully",
  "data": {
    "chat": {
      "id": 1,
      "user_id": 1,
      "company_id": 1,
      "title": "New Conversation",
      "created_at": "2026-06-27T22:00:00Z",
      "updated_at": "2026-06-27T22:02:00Z",
      "messages": [
        {
          "id": 1,
          "chat_id": 1,
          "role": "user",
          "content": "How do I get a refund?",
          "sources": null,
          "created_at": "2026-06-27T22:00:30Z"
        },
        {
          "id": 2,
          "chat_id": 1,
          "role": "assistant",
          "content": "To get a refund, please contact support...",
          "sources": [
            {
              "id": "1_1_4",
              "score": 0.92,
              "text": "Refund policy details...",
              "original_filename": "FAQ.pdf",
              "chunk_index": 4
            }
          ],
          "created_at": "2026-06-27T22:00:32Z"
        }
      ]
    }
  }
}
_____________________________

---

__________________________________
🌐Api #16: Send Message to Agent (Stream Response)
📌route: /api/chats/{chat_id}/messages
👉methode: POST
👉Query Parameter: None
👉Query URL: /api/chats/1/messages
👉Requires Bearer Token: YES
👉api body: (Template)
______________________
{
  "message": "How do I get a refund?"
}
_____________________________
👉Api output: Stream of plain text tokens
(Your frontend should read the stream and display tokens as they arrive)

---

---

## Next.js Streaming Chat Example
Here's how to handle streaming responses in Next.js:

```javascript
const sendMessage = async (chatId, message) => {
    const res = await fetch(`http://localhost:8000/api/chats/${chatId}/messages`, {
        method: "POST",
        headers: {
            "Content-Type": "application/json",
            "Authorization": `Bearer ${token}`
        },
        body: JSON.stringify({ message }),
    });

    if (!res.ok) {
        throw new Error("Failed to send message");
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();

    let fullResponse = "";
    while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        const text = decoder.decode(value);
        fullResponse += text;
        // Update your UI here (e.g., set a state variable)
        setCurrentResponse(fullResponse);
    }
};
```
