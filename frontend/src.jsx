import React, {
  useEffect,
  useState,
  useCallback
} from "react";

import { createRoot } from "react-dom/client";

import axios from "axios";

import {
  MessageCircle,
  FileText,
  Package,
  ClipboardList,
  RefreshCw,
  Send,
  Search,
  Menu,
  X,
  CheckCircle,
  Clock,
  AlertCircle,
  Phone,
  User,
  ShoppingBag,
  ExternalLink,
  Image,
  File,
  LoaderCircle
} from "lucide-react";

import "./style.css";


// --------------------------------------------------
// API CONFIGURATION
// --------------------------------------------------

const api = axios.create({
  baseURL:
    import.meta.env.VITE_API_URL ||
    "http://localhost:5000",
  timeout: 30000
});


// --------------------------------------------------
// HELPERS
// --------------------------------------------------

function formatDate(value) {

  if (!value) return "";

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return "";
  }

  return date.toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit"
  });
}


function getError(error) {

  return (
    error.response?.data?.error ||
    error.message ||
    "Something went wrong"
  );
}


function statusClass(status) {

  return String(status || "")
    .toLowerCase()
    .replaceAll("_", "-");
}


function parseExtraction(value) {

  if (!value) return {};

  if (typeof value === "object") {
    return value;
  }

  try {
    return JSON.parse(value);
  } catch {
    return {};
  }
}


// --------------------------------------------------
// MAIN APPLICATION
// --------------------------------------------------

function App() {

  const [tab, setTab] = useState("Inbox");

  const [conversations, setConversations] =
    useState([]);

  const [selectedCustomer, setSelectedCustomer] =
    useState(null);

  const [messages, setMessages] =
    useState([]);

  const [prescriptions, setPrescriptions] =
    useState([]);

  const [orders, setOrders] =
    useState([]);

  const [products, setProducts] =
    useState([]);

  const [reply, setReply] =
    useState("");

  const [search, setSearch] =
    useState("");

  const [pharmacist, setPharmacist] =
    useState("MediStation Pharmacist");

  const [selectedProducts, setSelectedProducts] =
    useState({});

  const [quantities, setQuantities] =
    useState({});

  const [notes, setNotes] =
    useState({});

  const [loading, setLoading] =
    useState(false);

  const [sending, setSending] =
    useState(false);

  const [notice, setNotice] =
    useState("");

  const [mobileSidebar, setMobileSidebar] =
    useState(false);


  // ------------------------------------------------
  // NOTIFICATION
  // ------------------------------------------------

  function notify(message) {

    setNotice(message);

    window.setTimeout(() => {
      setNotice("");
    }, 5000);
  }


  // ------------------------------------------------
  // LOAD CONVERSATIONS
  // ------------------------------------------------

  const loadConversations = useCallback(
    async () => {

      try {

        const response = await api.get(
          "/api/conversations"
        );

        setConversations(response.data || []);

      } catch (error) {

        notify(getError(error));

      }

    },
    []
  );


  // ------------------------------------------------
  // LOAD PRESCRIPTIONS
  // ------------------------------------------------

  const loadPrescriptions = useCallback(
    async () => {

      try {

        const response = await api.get(
          "/api/prescriptions"
        );

        setPrescriptions(response.data || []);

      } catch (error) {

        notify(getError(error));

      }

    },
    []
  );


  // ------------------------------------------------
  // LOAD ORDERS
  // ------------------------------------------------

  const loadOrders = useCallback(
    async () => {

      try {

        const response = await api.get(
          "/api/orders"
        );

        setOrders(response.data || []);

      } catch (error) {

        notify(getError(error));

      }

    },
    []
  );


  // ------------------------------------------------
  // LOAD PRODUCTS
  // ------------------------------------------------

  const loadProducts = useCallback(
    async () => {

      try {

        const response = await api.get(
          "/api/products"
        );

        setProducts(response.data || []);

      } catch (error) {

        notify(getError(error));

      }

    },
    []
  );


  // ------------------------------------------------
  // LOAD ALL DATA
  // ------------------------------------------------

  async function refreshAll() {

    setLoading(true);

    await Promise.all([
      loadConversations(),
      loadPrescriptions(),
      loadOrders(),
      loadProducts()
    ]);

    setLoading(false);
  }


  // ------------------------------------------------
  // LOAD SELECTED CUSTOMER MESSAGES
  // ------------------------------------------------

  const loadMessages = useCallback(
    async (customerId) => {

      if (!customerId) return;

      try {

        const response = await api.get(
          `/api/conversations/${customerId}/messages`
        );

        setMessages(response.data || []);

      } catch (error) {

        notify(getError(error));

      }

    },
    []
  );


  // ------------------------------------------------
  // INITIAL LOAD + AUTO REFRESH
  // ------------------------------------------------

  useEffect(() => {

    refreshAll();

    const interval = window.setInterval(() => {

      loadConversations();

      if (selectedCustomer) {

        loadMessages(
          selectedCustomer.customer_id
        );

      }

    }, 5000);

    return () => {
      window.clearInterval(interval);
    };

  }, [
    selectedCustomer,
    loadConversations,
    loadMessages
  ]);


  // ------------------------------------------------
  // SELECT CUSTOMER
  // ------------------------------------------------

  async function openConversation(customer) {

    setSelectedCustomer(customer);

    setReply("");

    await loadMessages(
      customer.customer_id
    );

  }


  // ------------------------------------------------
  // SEND REAL WHATSAPP MESSAGE
  // ------------------------------------------------

  async function sendReply() {

    if (!selectedCustomer) {

      notify("Select a customer first");

      return;
    }

    if (!reply.trim()) {

      notify("Enter a message");

      return;
    }

    setSending(true);

    try {

      await api.post(
        "/api/whatsapp/send",
        {
          customer_id:
            selectedCustomer.customer_id,

          message: reply.trim()
        }
      );

      setReply("");

      await loadMessages(
        selectedCustomer.customer_id
      );

      await loadConversations();

      notify("WhatsApp message sent successfully");

    } catch (error) {

      notify(getError(error));

    } finally {

      setSending(false);

    }

  }


  // ------------------------------------------------
  // PHARMACIST REVIEW
  // ------------------------------------------------

  async function reviewPrescription(
    prescription,
    decision
  ) {

    const productId =
      selectedProducts[prescription.id];

    const quantity =
      Number(
        quantities[prescription.id] || 1
      );

    const note =
      notes[prescription.id] || "";


    if (
      decision === "APPROVED" &&
      !productId
    ) {

      notify(
        "Please select the verified inventory product"
      );

      return;
    }


    if (
      decision === "APPROVED" &&
      quantity < 1
    ) {

      notify("Enter a valid quantity");

      return;
    }


    if (
      !window.confirm(
        `Are you sure you want to ${decision.toLowerCase()} this prescription?`
      )
    ) {

      return;
    }


    try {

      await api.post(
        `/api/prescriptions/${prescription.id}/review`,
        {
          decision,

          pharmacist_name: pharmacist,

          notes: note,

          product_id: productId,

          quantity
        }
      );


      notify(
        `Prescription ${decision.toLowerCase()} successfully`
      );

      await loadPrescriptions();

    } catch (error) {

      notify(getError(error));

    }

  }


  // ------------------------------------------------
  // CREATE ORDER
  // ------------------------------------------------

  async function createOrder(prescription) {

    if (
      !window.confirm(
        "Create an order for this approved prescription?"
      )
    ) {

      return;
    }


    try {

      const response = await api.post(
        "/api/orders",
        {
          prescription_id: prescription.id
        }
      );


      notify(
        `Order created: ${response.data.order_number}`
      );


      await Promise.all([
        loadOrders(),
        loadProducts(),
        loadPrescriptions()
      ]);

    } catch (error) {

      notify(getError(error));

    }

  }


  // ------------------------------------------------
  // UPDATE ORDER STATUS
  // ------------------------------------------------

  async function updateOrderStatus(
    order,
    status
  ) {

    try {

      await api.patch(
        `/api/orders/${order.id}/status`,
        {
          status
        }
      );

      notify("Order status updated");

      await loadOrders();

    } catch (error) {

      notify(getError(error));

    }

  }


  // ------------------------------------------------
  // FILTER CONVERSATIONS
  // ------------------------------------------------

  const filteredConversations =
    conversations.filter((customer) => {

      const term = search.toLowerCase();

      return (
        customer.name?.toLowerCase().includes(term) ||
        customer.phone?.includes(term)
      );

    });


  // ------------------------------------------------
  // SIDEBAR
  // ------------------------------------------------

  const navigation = [
    {
      name: "Inbox",
      icon: MessageCircle
    },
    {
      name: "Prescriptions",
      icon: FileText
    },
    {
      name: "Orders",
      icon: ClipboardList
    },
    {
      name: "Inventory",
      icon: Package
    }
  ];


  // ------------------------------------------------
  // RENDER
  // ------------------------------------------------

  return (

    <div className="app-layout">


      {/* SIDEBAR */}

      <aside
        className={
          mobileSidebar
            ? "sidebar mobile-open"
            : "sidebar"
        }
      >

        <div className="brand">

          <div className="brand-icon">
            +
          </div>

          <div>
            <h2>MediStation</h2>
            <span>PHARMACY MANAGEMENT</span>
          </div>

          <button
            className="mobile-close"
            onClick={() => setMobileSidebar(false)}
          >
            <X size={18}/>
          </button>

        </div>


        <div className="sidebar-section">
          WORKSPACE
        </div>


        <nav>

          {navigation.map((item) => {

            const Icon = item.icon;

            return (

              <button
                key={item.name}
                className={
                  tab === item.name
                    ? "nav-item active"
                    : "nav-item"
                }
                onClick={() => {

                  setTab(item.name);

                  setMobileSidebar(false);

                }}
              >

                <Icon size={19}/>

                <span>{item.name}</span>

                {item.name === "Inbox" && (
                  <span className="nav-count">
                    {conversations.length}
                  </span>
                )}

              </button>

            );

          })}

        </nav>


        <div className="sidebar-bottom">

          <div className="profile-icon">
            <User size={18}/>
          </div>

          <div>
            <b>Pharmacist workspace</b>
            <small>Local testing environment</small>
          </div>

        </div>

      </aside>


      {/* MAIN CONTENT */}

      <main className="main-content">


        {/* HEADER */}

        <header className="top-header">

          <div className="header-left">

            <button
              className="mobile-menu"
              onClick={() => setMobileSidebar(true)}
            >
              <Menu size={20}/>
            </button>

            <div>

              <div className="breadcrumb">
                MEDISTATION / WORKSPACE
              </div>

              <h1>{tab}</h1>

            </div>

          </div>


          <div className="header-actions">

            <span className="connection-label">
              <span className="online-dot"></span>
              Backend connected when API responds
            </span>

            <button
              className="refresh-button"
              onClick={refreshAll}
              disabled={loading}
            >

              <RefreshCw
                size={16}
                className={
                  loading ? "spin" : ""
                }
              />

              Refresh

            </button>

          </div>

        </header>


        {/* NOTICE */}

        {notice && (

          <div className="notice">

            <span>{notice}</span>

            <button
              onClick={() => setNotice("")}
            >
              <X size={16}/>
            </button>

          </div>

        )}


        {/* SAFETY MESSAGE */}

        <div className="safety-banner">

          <AlertCircle size={17}/>

          <span>
            Prescription medicines require verification by an
            authorized pharmacist. Never dispense based only
            on an uploaded image or automated message.
          </span>

        </div>


        {/* =========================================
            INBOX
        ========================================= */}

        {tab === "Inbox" && (

          <div className="inbox-layout">


            {/* CUSTOMER LIST */}

            <section className="customer-panel">

              <div className="panel-heading">

                <div>
                  <h2>WhatsApp Messages</h2>

                  <p>
                    Real customer conversations
                  </p>
                </div>

                <MessageCircle size={20}/>

              </div>


              <div className="search-box">

                <Search size={17}/>

                <input
                  value={search}
                  onChange={(e) =>
                    setSearch(e.target.value)
                  }
                  placeholder="Search customers..."
                />

              </div>


              <div className="customer-list">

                {filteredConversations.length === 0 && (

                  <div className="empty-state">

                    <MessageCircle size={30}/>

                    <b>No conversations yet</b>

                    <p>
                      Send a WhatsApp message to your Meta
                      test number to start.
                    </p>

                  </div>

                )}


                {filteredConversations.map((customer) => (

                  <button
                    key={customer.customer_id}
                    className={
                      selectedCustomer?.customer_id ===
                      customer.customer_id
                        ? "customer-item selected"
                        : "customer-item"
                    }
                    onClick={() =>
                      openConversation(customer)
                    }
                  >

                    <div className="customer-avatar">
                      {customer.name?.charAt(0)?.toUpperCase() || "C"}
                    </div>

                    <div className="customer-info">

                      <div className="customer-top">

                        <b>{customer.name}</b>

                        <small>
                          {formatDate(
                            customer.last_message_at
                          )}
                        </small>

                      </div>

                      <span>
                        {customer.last_message || "No messages"}
                      </span>

                      <small>
                        {customer.phone}
                      </small>

                    </div>

                  </button>

                ))}

              </div>

            </section>


            {/* CHAT PANEL */}

            <section className="chat-panel">

              {!selectedCustomer ? (

                <div className="empty-chat">

                  <div className="empty-chat-icon">
                    <MessageCircle size={35}/>
                  </div>

                  <h2>Select a conversation</h2>

                  <p>
                    Choose a customer to view messages and
                    respond through WhatsApp.
                  </p>

                </div>

              ) : (

                <>

                  <div className="chat-header">

                    <div className="customer-avatar">
                      {selectedCustomer.name?.charAt(0)?.toUpperCase() || "C"}
                    </div>

                    <div>

                      <b>{selectedCustomer.name}</b>

                      <small>
                        <Phone size={12}/>
                        {selectedCustomer.phone}
                      </small>

                    </div>

                  </div>


                  <div className="message-list">

                    {messages.length === 0 && (

                      <div className="empty-state">
                        No messages found.
                      </div>

                    )}


                    {messages.map((message) => (

                      <div
                        key={message.id}
                        className={
                          message.direction === "OUT"
                            ? "message-row outgoing"
                            : "message-row incoming"
                        }
                      >

                        <div className="message-bubble">

                          {message.message_type !== "text" && (

                            <div className="attachment-label">

                              {message.message_type === "image"
                                ? <Image size={15}/>
                                : <File size={15}/>
                              }

                              {message.message_type}

                            </div>

                          )}

                          <p>{message.body}</p>

                          <small>
                            {formatDate(message.created_at)}
                          </small>

                        </div>

                      </div>

                    ))}

                  </div>


                  <div className="reply-area">

                    <textarea
                      value={reply}
                      onChange={(e) =>
                        setReply(e.target.value)
                      }
                      placeholder="Type your WhatsApp reply..."
                      rows="2"
                      onKeyDown={(e) => {

                        if (
                          e.key === "Enter" &&
                          !e.shiftKey
                        ) {

                          e.preventDefault();

                          sendReply();

                        }

                      }}
                    />

                    <button
                      onClick={sendReply}
                      disabled={sending || !reply.trim()}
                    >

                      {sending
                        ? <LoaderCircle size={17} className="spin"/>
                        : <Send size={17}/>
                      }

                      Send WhatsApp Message

                    </button>

                  </div>

                </>

              )}

            </section>

          </div>

        )}


        {/* =========================================
            PRESCRIPTIONS
        ========================================= */}

        {tab === "Prescriptions" && (

          <section className="content-card">

            <div className="section-heading">

              <div>
                <h2>Prescription Verification</h2>

                <p>
                  Review original files and record pharmacist decisions.
                </p>
              </div>

              <FileText size={22}/>

            </div>


            <div className="pharmacist-setting">

              <label>
                Reviewing pharmacist name

                <input
                  value={pharmacist}
                  onChange={(e) =>
                    setPharmacist(e.target.value)
                  }
                />

              </label>

            </div>


            {prescriptions.length === 0 ? (

              <div className="empty-state">
                <FileText size={32}/>
                <b>No prescriptions received</b>
                <p>
                  Customer WhatsApp prescription uploads
                  will appear here.
                </p>
              </div>

            ) : (

              prescriptions.map((prescription) => {

                const extraction = parseExtraction(
                  prescription.extraction_json
                );

                const alreadyApproved =
                  prescription.status === "APPROVED";

                return (

                  <article
                    className="prescription-card"
                    key={prescription.id}
                  >

                    <div className="prescription-header">

                      <div>

                        <h3>
                          RX-{prescription.id}
                        </h3>

                        <p>
                          {prescription.customer_name}
                          {" · "}
                          {prescription.phone}
                        </p>

                      </div>

                      <span
                        className={
                          "status-badge " +
                          statusClass(prescription.status)
                        }
                      >
                        {prescription.status}
                      </span>

                    </div>


                    <div className="prescription-file">

                      <FileText size={22}/>

                      <div>

                        <b>
                          {prescription.file_name}
                        </b>

                        <small>
                          {prescription.mime_type}
                        </small>

                      </div>

                      <a
                        href={
                          `${api.defaults.baseURL}` +
                          `/api/prescriptions/${prescription.id}/file`
                        }
                        target="_blank"
                        rel="noreferrer"
                      >

                        <ExternalLink size={16}/>
                        View original

                      </a>

                    </div>


                    {extraction.notice && (

                      <div className="review-note">
                        {extraction.notice}
                      </div>

                    )}


                    <div className="prescription-form">

                      <label>

                        Match inventory product

                        <select
                          value={
                            selectedProducts[prescription.id] || ""
                          }
                          onChange={(e) =>
                            setSelectedProducts((old) => ({
                              ...old,
                              [prescription.id]: e.target.value
                            }))
                          }
                          disabled={alreadyApproved}
                        >

                          <option value="">
                            Select verified product
                          </option>

                          {products.map((product) => (

                            <option
                              key={product.id}
                              value={product.id}
                              disabled={
                                product.stock_quantity <= 0
                              }
                            >

                              {product.name}
                              {" · ₹"}
                              {product.price}
                              {" · Stock "}
                              {product.stock_quantity}

                            </option>

                          ))}

                        </select>

                      </label>


                      <label>

                        Quantity

                        <input
                          type="number"
                          min="1"
                          value={
                            quantities[prescription.id] || 1
                          }
                          onChange={(e) =>
                            setQuantities((old) => ({
                              ...old,
                              [prescription.id]: e.target.value
                            }))
                          }
                          disabled={alreadyApproved}
                        />

                      </label>


                      <label className="full-field">

                        Pharmacist notes

                        <textarea
                          rows="2"
                          value={
                            notes[prescription.id] || ""
                          }
                          onChange={(e) =>
                            setNotes((old) => ({
                              ...old,
                              [prescription.id]: e.target.value
                            }))
                          }
                          placeholder="Enter review notes..."
                        />

                      </label>

                    </div>


                    <div className="prescription-actions">

                      {!alreadyApproved && (

                        <>

                          <button
                            className="primary-button"
                            onClick={() =>
                              reviewPrescription(
                                prescription,
                                "APPROVED"
                              )
                            }
                          >

                            <CheckCircle size={16}/>
                            Approve + Match

                          </button>


                          <button
                            className="secondary-button"
                            onClick={() =>
                              reviewPrescription(
                                prescription,
                                "CLARIFICATION_REQUIRED"
                              )
                            }
                          >

                            Request clarification

                          </button>


                          <button
                            className="danger-button"
                            onClick={() =>
                              reviewPrescription(
                                prescription,
                                "REJECTED"
                              )
                            }
                          >

                            Reject

                          </button>

                        </>

                      )}


                      {alreadyApproved && (

                        <button
                          className="primary-button"
                          onClick={() =>
                            createOrder(prescription)
                          }
                        >

                          <ShoppingBag size={16}/>
                          Create Order

                        </button>

                      )}

                    </div>


                    <div className="review-meta">

                      {prescription.reviewed_by && (

                        <span>
                          Reviewed by {prescription.reviewed_by}
                        </span>

                      )}

                      {prescription.reviewed_at && (

                        <span>
                          {formatDate(prescription.reviewed_at)}
                        </span>

                      )}

                    </div>

                  </article>

                );

              })

            )}

          </section>

        )}


        {/* =========================================
            ORDERS
        ========================================= */}

        {tab === "Orders" && (

          <section className="content-card">

            <div className="section-heading">

              <div>
                <h2>Customer Orders</h2>

                <p>
                  Manage orders created from approved prescriptions.
                </p>
              </div>

              <ClipboardList size={22}/>

            </div>


            {orders.length === 0 ? (

              <div className="empty-state">
                <ShoppingBag size={32}/>
                <b>No orders found</b>
                <p>
                  Approved prescriptions can be converted
                  into orders.
                </p>
              </div>

            ) : (

              <div className="table-container">

                <table>

                  <thead>

                    <tr>
                      <th>Order ID</th>
                      <th>Customer</th>
                      <th>Phone</th>
                      <th>Amount</th>
                      <th>Status</th>
                      <th>Update</th>
                    </tr>

                  </thead>


                  <tbody>

                    {orders.map((order) => (

                      <tr key={order.id}>

                        <td>
                          <b>{order.order_number}</b>
                        </td>

                        <td>{order.customer_name}</td>

                        <td>{order.phone}</td>

                        <td>
                          ₹{order.total_amount}
                        </td>

                        <td>

                          <span
                            className={
                              "status-badge " +
                              statusClass(order.status)
                            }
                          >
                            {order.status}
                          </span>

                        </td>

                        <td>

                          <select
                            value={order.status}
                            onChange={(e) =>
                              updateOrderStatus(
                                order,
                                e.target.value
                              )
                            }
                            disabled={
                              order.status === "CANCELLED" ||
                              order.status === "DELIVERED"
                            }
                          >

                            <option value="CONFIRMED">
                              CONFIRMED
                            </option>

                            <option value="PROCESSING">
                              PROCESSING
                            </option>

                            <option value="DISPATCHED">
                              DISPATCHED
                            </option>

                            <option value="DELIVERED">
                              DELIVERED
                            </option>

                            <option value="CANCELLED">
                              CANCELLED
                            </option>

                          </select>

                        </td>

                      </tr>

                    ))}

                  </tbody>

                </table>

              </div>

            )}

          </section>

        )}


        {/* =========================================
            INVENTORY
        ========================================= */}

        {tab === "Inventory" && (

          <section className="content-card">

            <div className="section-heading">

              <div>
                <h2>Medicine Inventory</h2>

                <p>
                  Product information retrieved from MySQL.
                </p>
              </div>

              <Package size={22}/>

            </div>


            {products.length === 0 ? (

              <div className="empty-state">
                No inventory products found.
              </div>

            ) : (

              <div className="product-grid">

                {products.map((product) => (

                  <article
                    className="product-card"
                    key={product.id}
                  >

                    <div className="product-icon">
                      <Package size={22}/>
                    </div>

                    <h3>{product.name}</h3>

                    <p>{product.brand}</p>

                    <div className="product-price">
                      ₹{product.price}
                    </div>

                    <div className="product-stock">

                      <span>
                        Stock: {product.stock_quantity}
                      </span>

                      <span>
                        {product.stock_quantity > 0
                          ? "Available"
                          : "Out of stock"}
                      </span>

                    </div>

                    <div className="product-rx">

                      {product.requires_prescription
                        ? "Prescription required"
                        : "Non-prescription item"}

                    </div>

                  </article>

                ))}

              </div>

            )}

          </section>

        )}


        {/* FOOTER */}

        <footer className="app-footer">

          MediStation Pharmacy Management System

          <span>
            React.js · Flask · MySQL · WhatsApp Cloud API
          </span>

        </footer>

      </main>

    </div>

  );

}


createRoot(
  document.getElementById("root")
).render(
  <React.StrictMode>
    <App/>
  </React.StrictMode>
);