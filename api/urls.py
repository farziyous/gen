from django.urls import path
from . import views

urlpatterns = [
    path('products/filters/', views.ProductFiltersView.as_view(), name='product-filters'),
    path('products/by-ids/', views.ProductsByIdsView.as_view(), name='products-by-ids'),
    path('products/', views.ProductListView.as_view(), name='product-list'),
    path('products/<str:slug>/', views.ProductDetailView.as_view(), name='product-detail'),
    path('articles/', views.ArticleListView.as_view(), name='article-list'),
    path('articles/<str:slug>/', views.ArticleDetailView.as_view(), name='article-detail'),
    path('cart/', views.CartView.as_view(), name='cart'),
    path('cart/add/', views.CartAddView.as_view(), name='cart-add'),
    path('cart/merge/', views.CartMergeView.as_view(), name='cart-merge'),
    path('cart/items/<int:pk>/', views.CartItemView.as_view(), name='cart-item'),
    path('checkout/', views.CheckoutView.as_view(), name='checkout'),
    path('orders/', views.OrderListView.as_view(), name='order-list'),
    path('orders/<int:pk>/', views.OrderDetailView.as_view(), name='order-detail'),
    path('orders/<int:pk>/pay/', views.PayOrderView.as_view(), name='order-pay'),
    path('payment/callback/', views.PaymentCallbackView.as_view(), name='payment-callback'),
    path('shipping/quote/', views.ShippingQuoteView.as_view(), name='shipping-quote'),
    path('contact/', views.ContactView.as_view(), name='contact'),
    path('products/<str:slug>/related/', views.RelatedProductsView.as_view(), name='product-related'),
]